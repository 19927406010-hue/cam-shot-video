#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
生成 README 里用的两张文档图（之前是手工拼的，没法复现）。

    python scripts/make_docs.py                       # 从 examples/demo.mp4 生成两张图
    python scripts/make_docs.py --video out.mp4 --outdocs docs

preview.jpg     同一镜的三个阶段：取景（窗内是照片）→ 显影中 → 显影完成
storyboard.jpg  三个镜头各取「显影完成」一帧，横排做分镜对照

抽帧靠 ffmpeg（优先 imageio-ffmpeg 自带），拼图靠 Pillow。
"""

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from PIL import Image, ImageDraw, ImageFont            # noqa: E402

import make_video as mv                                # noqa: E402

W, H = 1300, 823                                       # 输出尺寸（16:10）
GAP = 7                                                # 格间距
PAD_BOTTOM = 118                                       # 下方标签区高度
CREAM = (247, 230, 201)                                # 奶油纸底 #F7E6C9
INK = (59, 44, 31)                                     # 深棕 #3B2C1F
PAPER_WHITE = (255, 252, 245)

FONT_CANDS = [
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\msyhl.ttc",
    r"C:\Windows\Fonts\PingFang.ttc",
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
]


def font(size):
    for p in FONT_CANDS:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:                          # noqa: BLE001
                continue
    return ImageFont.load_default()


def grab(ffmpeg, video, t, dst: Path):
    """按时间点抽一帧，失败就重试一次（-ss 放在 -i 前是快速定位）"""
    for _ in range(2):
        subprocess.run([
            ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-ss", f"{t:.3f}", "-i", str(video),
            "-frames:v", "1", "-q:v", "2", str(dst),
        ], check=False)
        if dst.exists() and dst.stat().st_size > 0:
            return dst
    raise RuntimeError(f"抽帧失败：{t}s")


def cell(im, w, h):
    """把 9:16 帧按 cover 塞进格子（上下会裁掉一点，卡片本身不受影响）"""
    s = max(w / im.width, h / im.height)
    im = im.resize((max(w, round(im.width * s)), max(h, round(im.height * s))), Image.LANCZOS)
    x, y = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((x, y, x + w, y + h))


def compose(frames, labels, out_path: Path, title_size=21, sub_size=17):
    n = len(frames)
    cw = (W - GAP * (n - 1)) // n
    ch = H - PAD_BOTTOM
    canvas = Image.new("RGB", (W, H), CREAM)
    d = ImageDraw.Draw(canvas)

    f_main, f_sub = font(title_size), font(sub_size)

    for i, (fp, lines) in enumerate(zip(frames, labels)):
        x = i * (cw + GAP)
        canvas.paste(cell(Image.open(fp).convert("RGB"), cw, ch), (x, 0))
        # 标签区：头顶一条细线，文字左对齐（和原图一致）
        ty = ch + 14
        for j, line in enumerate(lines):
            f = f_main if j == 0 else f_sub
            d.text((x + 6, ty), line, font=f, fill=INK)
            ty += title_size + 6 if j == 0 else sub_size + 6

    canvas.save(out_path, quality=92, subsampling=0)
    return out_path


def main():
    ap = argparse.ArgumentParser(description="生成 README 用的文档图")
    ap.add_argument("--video", default="examples/demo.mp4")
    ap.add_argument("--outdocs", default="docs")
    ap.add_argument("--shot-ms", type=int, default=4000, help="每镜时长，用于算时间点")
    args = ap.parse_args()

    video = Path(args.video)
    if not video.exists():
        print(json.dumps({"ok": False, "error": f"找不到视频：{video}"}, ensure_ascii=False))
        sys.exit(1)

    ffmpeg = mv.find_ffmpeg()
    if not ffmpeg:
        print(json.dumps({"ok": False, "error": "没有找到 ffmpeg"}, ensure_ascii=False))
        sys.exit(1)

    outdir = Path(args.outdocs)
    outdir.mkdir(parents=True, exist_ok=True)
    shot = args.shot_ms / 1000.0
    tmp = Path(tempfile.mkdtemp(prefix="camdocs-"))

    # 显影完成发生在快门后 0.35s 开始、约 0.45s 结束，取每镜起点 + 3.2s 最保险
    DONE = 3.2
    # preview 的三个阶段：取景中（1.30s，卡片已落定、还没按快门）、显影中（1.68s）、完成
    p_frames = [grab(ffmpeg, video, t, tmp / f"p{i}.jpg")
                for i, t in enumerate((1.30, 1.68, DONE), 1)]
    compose(p_frames, [
        ["① 举着相机取景", "窗内就是窗外那张照片"],
        ["② 咔嚓后显影中", "整窗溶解 0.4s"],
        ["③ 显影完成", "手绘漫画定住 2 秒"],
    ], outdir / "preview.jpg")

    shots = [grab(ffmpeg, video, i * shot + DONE, tmp / f"s{i}.jpg")
             for i in range(3)]
    compose(shots, [["镜 1 · 日落海滩"], ["镜 2 · 夜城"], ["镜 3 · 森林"]],
            outdir / "storyboard.jpg", title_size=19)

    print(json.dumps({
        "ok": True,
        "files": [str(outdir / "preview.jpg"), str(outdir / "storyboard.jpg")],
        "size": [W, H],
    }, ensure_ascii=False))


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:                                  # noqa: BLE001
        pass
    main()
