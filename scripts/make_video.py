#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
cam-shot-video 主入口：3 张照片 -> 12 秒「手绘相机取景」竖屏视频

用法：
    python make_video.py --images a.jpg b.jpg c.jpg --out out.mp4
    python make_video.py --images a.jpg b.jpg c.jpg --art a_art.jpg b_art.jpg c_art.jpg --out out.mp4

参数见 --help。渲染依赖本机 Chrome；合成依赖 ffmpeg（优先用 imageio_ffmpeg 自带的）。
"""

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
ASSETS = SKILL_DIR / "assets"

W, H = 1080, 1920          # 成片尺寸

# 卡片与取景窗在成片里的真实几何（必须和 stage.css / stage.html 保持一致）
CARD_W = 0.84 * W
CARD_H = CARD_W * 980 / 1000
CARD_X = (W - CARD_W) / 2
CARD_Y = (H - CARD_H) / 2
WIN_BOX = (
    round(CARD_X + 0.086 * CARD_W),
    round(CARD_Y + 0.34286 * CARD_H),
    round(0.65 * CARD_W),
    round(0.55612 * CARD_H),
)
WIN_W, WIN_H = WIN_BOX[2] * 2, WIN_BOX[3] * 2   # 显影图用 2 倍像素，缩放不糊

# 快门时刻（ms，相对每镜起点）。必须和 assets/stage.js 里的 SHUTTER 一致，
# 否则快门声会和画面里的震动/显影错开。
SHUTTER_MS = 1450

IMG_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".heic", ".heif"}


# --------------------------------------------------------------------------
# 基础工具
# --------------------------------------------------------------------------
def die(msg, code=1):
    print(json.dumps({"ok": False, "error": msg}, ensure_ascii=False))
    sys.exit(code)


def log(msg):
    print(f"[cam-shot] {msg}", file=sys.stderr, flush=True)


def find_ffmpeg():
    env = os.environ.get("FFMPEG_PATH")
    if env and Path(env).exists():
        return env
    try:
        import imageio_ffmpeg
        p = imageio_ffmpeg.get_ffmpeg_exe()
        if p and Path(p).exists():
            return p
    except Exception:
        pass
    for name in ("ffmpeg", "ffmpeg.exe"):
        p = shutil.which(name)
        if p:
            return p
    return None


def find_node():
    for name in ("node", "node.exe"):
        p = shutil.which(name)
        if p:
            return p
    for p in (r"C:\Program Files\nodejs\node.exe", "/usr/local/bin/node", "/opt/homebrew/bin/node"):
        if Path(p).exists():
            return p
    return None


def find_chrome():
    for key in ("CHROME_PATH", "CHROME_BIN"):
        env = os.environ.get(key)
        if env and Path(env).exists():
            return env
    local = os.environ.get("LOCALAPPDATA", "")
    cands = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.join(local, "Google", "Chrome", "Application", "chrome.exe") if local else "",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        # Linux：root 容器 / CI 里的常见位置
        "/usr/bin/google-chrome",
        "/usr/bin/google-chrome-stable",
        "/opt/google/chrome/chrome",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
        "/usr/lib/chromium/chromium",
        "/usr/lib/chromium-browser/chromium-browser",
        "/snap/bin/chromium",
    ]
    for p in cands:
        if p and Path(p).exists():
            return p
    return None


def chrome_flags():
    """root 身份下 Chrome 必须带 --no-sandbox，否则直接退出。
    容器 / CI / 云端 agent 沙箱基本都是 root，所以默认加上；
    本机想保留沙箱就设 CAMSHOT_SANDBOX=1。"""
    if os.environ.get("CAMSHOT_SANDBOX") == "1":
        return []
    return ["--no-sandbox", "--disable-setuid-sandbox"]


# --------------------------------------------------------------------------
# 图像处理
# --------------------------------------------------------------------------
def load_rgb(p: Path):
    from PIL import Image, ImageOps
    try:
        im = Image.open(p)
        im = ImageOps.exif_transpose(im)
        return im.convert("RGB")
    except Exception as e:
        raise RuntimeError(f"打不开图片 {p.name}: {e}（HEIC 请先转成 jpg）")


def cover(im, w, h):
    """等比铺满并居中裁切（= CSS object-fit: cover）"""
    from PIL import Image
    sw, sh = im.size
    s = max(w / sw, h / sh)
    im = im.resize((max(w, round(sw * s)), max(h, round(sh * s))), Image.LANCZOS)
    x = (im.width - w) // 2
    y = (im.height - h) // 2
    return im.crop((x, y, x + w, y + h))


def sketch_overlay(x, thr=56, op=0.62, brown=(74, 52, 38)):
    """兜底：保留原色，只叠一层手绘描边（不量化颜色，避免脏块）"""
    from PIL import Image, ImageFilter, ImageOps, ImageEnhance

    base = ImageEnhance.Color(ImageEnhance.Contrast(x).enhance(1.06)).enhance(1.12)

    g = ImageOps.grayscale(x.filter(ImageFilter.MedianFilter(3)))
    g = ImageOps.autocontrast(g.filter(ImageFilter.FIND_EDGES), cutoff=1)
    mask = g.point(lambda v: 255 if v > thr else 0).filter(ImageFilter.GaussianBlur(0.7))
    mask = mask.point(lambda v: int(v * op))

    out = base.copy()
    out.paste(Image.new("RGB", x.size, brown), (0, 0), mask)
    return Image.blend(out, Image.new("RGB", x.size, (247, 230, 201)), 0.05)


def window_crop(frame_1080x1920):
    """把整幅画面按取景窗位置裁出来 —— 保证窗内画面和窗外背景是同一处取景"""
    from PIL import Image
    x, y, w, h = WIN_BOX
    return frame_1080x1920.crop((x, y, x + w, y + h)).resize((WIN_W, WIN_H), Image.LANCZOS)


def is_window_space(im, tol=0.06):
    """判断这张图是不是已经按取景窗比例裁好了（宽高比 ≈ 窗的 1.19:1）。
    图生图直接产出「窗口构图」时，比整帧 9:16 更准，也省一次裁切。"""
    r = im.size[0] / max(im.size[1], 1)
    t = WIN_W / WIN_H
    return abs(r - t) / t < tol


# --------------------------------------------------------------------------
# 渲染
# --------------------------------------------------------------------------
def render_with_node(node, chrome, build_dir: Path, frames_dir: Path, fps: int):
    script = SKILL_DIR / "scripts" / "render_frames.mjs"
    cmd = [node, str(script), "--dir", str(build_dir), "--out", str(frames_dir), "--fps", str(fps)]
    if chrome:
        cmd += ["--chrome", chrome]
    log("逐帧渲染中（Chrome 无头）…")
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"逐帧渲染失败：{(r.stderr or r.stdout).strip()[-800:]}")
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        return {}


def render_slow(chrome, build_dir: Path, frames_dir: Path, fps: int, total_ms: int):
    """没有 Node 时的兜底：每帧起一个 Chrome 截图（慢 5~10 倍）"""
    total = round(total_ms / 1000 * fps)
    # file:// 下不能 fetch，把 manifest 内联进页面
    man = json.loads((build_dir / "manifest.json").read_text(encoding="utf-8"))
    (build_dir / "inline.js").write_text(
        "window.__MANIFEST__=" + json.dumps(man, ensure_ascii=False) + ";", "utf-8")
    html = (build_dir / "stage.html").read_text(encoding="utf-8")
    html = html.replace('<script src="stage.js"></script>',
                        '<script src="inline.js"></script>\n<script src="stage.js"></script>')
    (build_dir / "stage.html").write_text(html, encoding="utf-8")
    log(f"未找到 Node，改用慢速模式渲染 {total} 帧…")
    for f in range(total):
        t = f * 1000 / fps
        out = frames_dir / f"frame_{f:05d}.jpg"
        cmd = [
            chrome, "--headless=new", *chrome_flags(), "--disable-gpu",
            "--hide-scrollbars",
            "--window-size=1080,1920", "--force-device-scale-factor=1",
            f"--screenshot={out}", "--virtual-time-budget=1200",
            f"file://{(build_dir / 'stage.html').as_posix()}?t={t:.0f}",
        ]
        subprocess.run(cmd, capture_output=True)
        if f % 20 == 0:
            log(f"  {f}/{total}")


def encode(ffmpeg, frames_dir: Path, out_path: Path, fps: int,
           audio: str | None, click_at: list[int], sound: bool):
    inputs = ["-framerate", str(fps), "-i", str(frames_dir / "frame_%05d.jpg")]

    filters, maps = [], ["-map", "0:v"]
    if audio:
        inputs += ["-i", audio]
        maps += ["-map", "1:a", "-shortest"]
        filters = None
    elif sound and click_at:
        # 合成快门声：噪声爆发 + 高通，扣在每个镜头的咔嚓点
        click_wav = frames_dir.parent / "click.wav"
        subprocess.run([
            ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i",
            "anoisesrc=d=0.09:c=white:a=0.8,highpass=f=1100,lowpass=f=6500,"
            "afade=t=out:st=0.012:d=0.075,volume=0.45",
            str(click_wav),
        ], check=True)
        for _ in click_at:
            inputs += ["-i", str(click_wav)]
        parts = []
        for i, ms in enumerate(click_at):
            idx = i + 1
            parts.append(f"[{idx}]adelay={ms}|{ms}[a{i}]")
        mix = "".join(f"[a{i}]" for i in range(len(click_at)))
        filters = ";".join(parts) + f";{mix}amix=inputs={len(click_at)}:normalize=0[a]"
        maps = ["-map", "0:v", "-map", "[a]"]

    cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error"] + inputs
    if filters:
        cmd += ["-filter_complex", filters]
    cmd += maps
    if audio:
        cmd += ["-c:a", "aac", "-b:a", "128k"]
    elif sound and click_at:
        cmd += ["-c:a", "aac", "-b:a", "96k"]
    cmd += [
        # JPEG 序列帧是全彩域，必须显式转成 bt709 有限范围，否则部分播放器偏色
        "-vf", f"scale={W}:{H}:out_color_matrix=bt709:out_range=tv,format=yuv420p",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p", "-profile:v", "high", "-level", "4.1",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        "-color_range", "tv",
        "-r", str(fps),
        "-movflags", "+faststart",
        str(out_path),
    ]
    log("编码中…")
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg 编码失败：{r.stderr[-800:]}")


# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="3 张图 -> 12 秒手绘相机取景竖屏视频")
    ap.add_argument("--images", nargs="+", required=True, help="背景实拍图（2~6 张，建议 3 张）")
    ap.add_argument("--art", nargs="+", default=None, help="每张对应的手绘显影图（不传则自动漫画化）")
    ap.add_argument("--out", default="cam-shot.mp4", help="输出 mp4 路径")
    ap.add_argument("--title", default="2026 高光时刻", help="相机上的文字")
    ap.add_argument("--shot-ms", type=int, default=4000, help="每个镜头时长(ms)，默认 4000")
    ap.add_argument("--bg-motion", action="store_true",
                    help="底图缓慢推近（Ken Burns）。默认关闭：底图完全静止，只有相机卡片在动")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--rot", default=None, help="每个镜头倾角，逗号分隔，如 -7,5,-4")
    ap.add_argument("--audio", default=None, help="背景音乐文件（自带声音会覆盖快门声）")
    ap.add_argument("--no-sound", action="store_true", help="不要合成快门声")
    ap.add_argument("--build", default=None, help="保留中间文件目录（调版式时用）")
    args = ap.parse_args()

    imgs = [Path(p) for p in args.images]
    if not (2 <= len(imgs) <= 6):
        die("需要 2~6 张图（推荐 3 张 = 12 秒）")
    for p in imgs:
        if not p.exists():
            die(f"找不到图片：{p}")

    arts = [Path(p) for p in args.art] if args.art else []
    if arts and len(arts) != len(imgs):
        die("--art 数量必须和 --images 一致")

    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        die("没有找到 ffmpeg，请安装或设置 FFMPEG_PATH")
    chrome = find_chrome()
    node = find_node()

    build = Path(args.build) if args.build else Path(tempfile.mkdtemp(prefix="camshot-"))
    build.mkdir(parents=True, exist_ok=True)
    frames = build / "frames"
    frames.mkdir(exist_ok=True)

    # 1. 模板
    for f in ("stage.html", "stage.css", "stage.js"):
        shutil.copy2(ASSETS / f, build / f)

    # 2. 背景
    log(f"处理 {len(imgs)} 张素材…")
    shots = []
    for i, p in enumerate(imgs, 1):
        im = cover(load_rgb(p), W, H)
        name = f"bg{i}.jpg"
        im.save(build / name, quality=92, subsampling=1)

        art_name = f"art{i}.jpg"
        if arts:
            a_src = load_rgb(arts[i - 1])
            if is_window_space(a_src):
                # 已经是「取景窗构图」的图（比例如 1.19:1），直接缩放，不要再裁一刀
                from PIL import Image as _I
                aim = a_src.resize((WIN_W, WIN_H), _I.LANCZOS)
            else:
                # 整帧构图（9:16）：先对齐到和背景同样的构图，再按取景窗裁
                aim = window_crop(cover(a_src, W, H))
        else:
            aim = sketch_overlay(window_crop(im))
        aim.save(build / art_name, quality=92, subsampling=1)

        shots.append({"bg": name, "art": art_name})

    # 3. 倾角
    rots = []
    if args.rot:
        rots = [float(x) for x in args.rot.split(",") if x.strip()]
    default_rot = [-7, 5, -4, 6, -6, 4]
    for i, s in enumerate(shots):
        s["rot"] = rots[i] if i < len(rots) else default_rot[i % len(default_rot)]

    manifest = {
        "title": args.title,
        "shotMs": args.shot_ms,
        "fps": args.fps,
        "width": W, "height": H,
        "bgMotion": bool(args.bg_motion),
        "shots": shots,
    }
    (build / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), "utf-8")

    total_ms = args.shot_ms * len(shots)
    out_path = Path(args.out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # 4. 渲染
    if node:
        render_with_node(node, chrome, build, frames, args.fps)
    elif chrome:
        render_slow(chrome, build, frames, args.fps, total_ms)
    else:
        die("没有 Chrome 也没有 Node，无法渲染")

    n = len(list(frames.glob("frame_*.jpg")))
    if n == 0:
        die("没有生成任何帧")
    log(f"共 {n} 帧")

    # 5. 合成
    # 快门声必须和 stage.js 里的 SHUTTER 对齐，否则声音会脱离画面
    click_at = [round(i * args.shot_ms) + SHUTTER_MS for i in range(len(shots))]
    encode(ffmpeg, frames, out_path, args.fps, args.audio, click_at, not args.no_sound)

    size = out_path.stat().st_size / 1024 / 1024
    if not args.build:
        shutil.rmtree(build, ignore_errors=True)

    print(json.dumps({
        "ok": True,
        "video": str(out_path),
        "duration": round(total_ms / 1000, 2),
        "fps": args.fps,
        "shots": len(shots),
        "sizeMB": round(size, 2),
    }, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        die(str(e))
