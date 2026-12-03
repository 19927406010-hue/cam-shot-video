#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
图生图前后处理：把「整帧照片」和「取景窗」之间的换算固定下来，不再手敲长命令。

AI 重绘只发生在取景窗里，所以喂给模型的应该是「窗口构图」，而不是整张 9:16 照片——
整帧丢进去，模型会把脸画在画面中央，缩放裁切后窗里只剩半个下巴。

三个子命令：

    # 1) 裁出取景窗区域，左右补到 3:2（1536×1024），这张才是喂给 ImageGen 的
    python scripts/prep_art.py crop --images p1.jpg p2.jpg p3.jpg --outdir art_src

    # 2) 把生成结果裁回取景窗比例 1.19:1（1180×988），作为 --art 传给 make_video.py
    python scripts/prep_art.py back --images gen1.jpg gen2.jpg gen3.jpg --outdir art

    # 3) 只想看看「窗里到底是什么」（自检用，替代一长串 python -c）
    python scripts/prep_art.py win --images bg1.jpg --outdir preview --scale 2

几何常量全部从 make_video.py 导入，改卡片比例时只需改那一处。
"""

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from PIL import Image                                    # noqa: E402

import make_video as mv                                  # noqa: E402

W, H = mv.W, mv.H
WIN_BOX = mv.WIN_BOX                                     # (x, y, w, h) 在 1080×1920 里
WIN_W, WIN_H = mv.WIN_W, mv.WIN_H                        # 1180 × 988
WIN_AR = WIN_W / WIN_H                                   # ≈ 1.1943

GEN_AR = 3 / 2                                           # 图生图按 3:2 出图
GEN_SIZE = (1536, 1024)                                   # ImageGen 的横向尺寸


def cover(im, w, h):
    s = max(w / im.width, h / im.height)
    im = im.resize((max(w, round(im.width * s)), max(h, round(im.height * s))), Image.LANCZOS)
    x, y = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((x, y, x + w, y + h))


def load(p: Path):
    im = Image.open(p)
    try:
        from PIL import ImageOps
        im = ImageOps.exif_transpose(im)
    except Exception:                                     # noqa: BLE001
        pass
    return im.convert("RGB")


def _even(n):
    return int(round(n / 2) * 2)


def pad_box():
    """把取景窗左右各撑一点，凑成 3:2 —— 窗口本身是 1.19:1，比 3:2 更「瘦」。

    以窗口高度为准，宽度补到 h*1.5，多出来的左右均分。
    返回 (x0, y0, x1, y1)，已钳制在画布内。
    """
    x, y, w, h = WIN_BOX
    need_w = _even(h * GEN_AR)                            # 494 * 1.5 = 741
    extra = max(0, need_w - w)
    left = extra // 2
    right = extra - left
    x0, x1 = x - left, x + w + right
    # 贴边时向内借位，保证宽度仍然精确（取景窗远离边缘，正常不会触发）
    if x0 < 0:
        x1 -= x0
        x0 = 0
    if x1 > W:
        x0 -= x1 - W
        x1 = W
    return x0, y, x1, y + h


def do_crop(args):
    x, y, w, h = WIN_BOX
    x0, y0, x1, y1 = pad_box()
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    results = []
    for i, p in enumerate([Path(x) for x in args.images], 1):
        im = cover(load(p), W, H)                          # 先按成片取景铺满
        im = im.crop((x0, y0, x1, y1)).resize(GEN_SIZE, Image.LANCZOS)
        out = outdir / f"{i}.jpg"
        im.save(out, quality=95, subsampling=0)
        results.append({"src": str(p), "out": str(out), "size": list(im.size)})
        print(f"  {p.name} → {out}  {im.size[0]}×{im.size[1]}  (窗口 {w}×{h} 居中，左右各补 {x - x0}/{x1 - (x + w)}px)")

    return {"ok": True, "mode": "crop", "count": len(results), "files": results,
            "crop_box": [x0, y0, x1, y1]}


def do_back(args):
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    results = []
    for i, p in enumerate([Path(x) for x in args.images], 1):
        im = load(p)
        ar = im.width / im.height
        if abs(ar - GEN_AR) / GEN_AR < 0.02:
            # 标准 3:2 生成图：居中裁回窗口比例（左右各去掉一圈「补出来的边」）
            cw = _even(im.height * WIN_AR)
            cw = min(cw, im.width)
            x0 = (im.width - cw) // 2
            im = im.crop((x0, 0, x0 + cw, im.height))
            note = f"3:2 → 裁掉左右 {x0}px"
        elif abs(ar - WIN_AR) / WIN_AR < 0.02:
            note = "已是窗口比例，直接缩放"
        else:
            im = cover(im, _even(im.height * WIN_AR), im.height)
            note = f"比例 {ar:.2f} 非标准，按 cover 裁到窗口比例"
        im = im.resize((WIN_W, WIN_H), Image.LANCZOS)
        out = outdir / f"{i}.jpg"
        im.save(out, quality=95, subsampling=0)
        results.append({"src": str(p), "out": str(out), "size": list(im.size)})
        print(f"  {p.name} → {out}  {WIN_W}×{WIN_H}  ({note})")

    return {"ok": True, "mode": "back", "count": len(results), "files": results}


def do_win(args):
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    x, y, w, h = WIN_BOX
    s = max(1, args.scale)

    results = []
    for i, p in enumerate([Path(x) for x in args.images], 1):
        im = cover(load(p), W, H).crop((x, y, x + w, y + h))
        if s != 1:
            im = im.resize((w * s, h * s), Image.LANCZOS)
        out = outdir / f"{i}_win.jpg"
        im.save(out, quality=95, subsampling=0)
        results.append({"src": str(p), "out": str(out), "size": list(im.size)})
        print(f"  {p.name} → {out}  {im.size[0]}×{im.size[1]}")
        print(f"      这就是 1.45s 后窗里会出现的画面；没有脸/主体就换 compose_bg.py 重排构图")

    return {"ok": True, "mode": "win", "count": len(results), "files": results}


def main():
    ap = argparse.ArgumentParser(description="图生图前后处理（取景窗换算）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    for name, hlp in (("crop", "整帧照片 → 3:2 窗口构图（喂给图生图）"),
                      ("back", "生成结果 → 1.19:1 显影图（给 --art）"),
                      ("win", "只裁出取景窗，检查里面是什么")):
        sp = sub.add_parser(name, help=hlp)
        sp.add_argument("--images", nargs="+", required=True, help="输入图，顺序即输出序号")
        sp.add_argument("--outdir", default=None, help="输出目录（默认 ./art_out）")
        if name == "win":
            sp.add_argument("--scale", type=int, default=1, help="放大倍数，默认 1")

    args = ap.parse_args()
    if not args.outdir:
        args.outdir = "art_out"

    for p in [Path(x) for x in args.images]:
        if not p.exists():
            print(json.dumps({"ok": False, "error": f"找不到图片：{p}"}, ensure_ascii=False))
            sys.exit(1)

    fn = {"crop": do_crop, "back": do_back, "win": do_win}[args.cmd]
    print(f"[cam-shot] {args.cmd}：{len(args.images)} 张")
    print(json.dumps(fn(args), ensure_ascii=False))


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:                                      # noqa: BLE001
        pass
    main()
