#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成一套「无真人素材」的演示场景，用于 README 效果示例与冒烟测试。

输出两组图：
  1_photo.jpg / 2_photo.jpg / 3_photo.jpg   1080x1920 实拍风格底图
  1_art.jpg   / 2_art.jpg   / 3_art.jpg     1180x988 手绘风格显影图（取景窗比例）

同一套元素坐标被两个 painter 分别绘制：photo 版走渐变与柔和光影，
art 版走平涂色块 + 深棕粗描边 + 奶油纸底，用来演示「咔嚓后窗内显影」的对比。

用法：
    python examples/gen_demo_assets.py --out examples/assets
"""

import argparse
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

# 成片画布与取景窗（必须与 scripts/make_video.py 的 WIN_BOX 一致）
W, H = 1080, 1920
WIN = (164, 820, 590, 494)
ART_W, ART_H = 1180, 988

INK = (59, 44, 31)        # 手绘勾线色
PAPER = (247, 230, 201)   # 奶油纸底


# ---------------------------------------------------------------------------
# 坐标映射：元素统一用「整帧归一化坐标」(U, V) 描述
# ---------------------------------------------------------------------------
def make_T(canvas_w, canvas_h, rect):
    """返回 (映射函数, 尺度)。rect 是本画布对应的整帧像素区域。"""
    x0, y0, rw, rh = rect

    def T(U, V):
        px = (U * W - x0) / rw * canvas_w
        py = (V * H - y0) / rh * canvas_h
        return px, py

    return T, canvas_w / rw


def lerp(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def vgradient(draw, w, h, stops):
    """stops = [(v, color), ...]，按 V（0~1 的整帧纵向比例）插值。

    注意：画布可能只覆盖整帧的一段（如取景窗），所以着色也要按覆盖区间取。
    """
    for y in range(h):
        v = y / max(h - 1, 1)
        col = _sample(stops, v)
        draw.line([(0, y), (w, y)], fill=col)


def _sample(stops, v):
    if v <= stops[0][0]:
        return stops[0][1]
    if v >= stops[-1][0]:
        return stops[-1][1]
    for i in range(len(stops) - 1):
        v0, c0 = stops[i]
        v1, c1 = stops[i + 1]
        if v0 <= v <= v1:
            t = 0 if v1 == v0 else (v - v0) / (v1 - v0)
            return lerp(c0, c1, t)
    return stops[-1][1]


# ---------------------------------------------------------------------------
# 三个场景：元素用 (U,V) 描述，两个 painter 各画一遍
# ---------------------------------------------------------------------------
def scene_sunset():
    """日落海滩：太阳与海平线落在取景窗正中。"""
    return dict(
        name="sunset",
        sky=[(0.00, (255, 170, 120)), (0.35, (255, 140, 130)),
             (0.62, (255, 175, 140)), (0.70, (255, 210, 160))],
        ground=[(0.660, (86, 122, 168)), (0.740, (60, 92, 140)),
                (0.800, (238, 214, 178)), (1.00, (250, 232, 200))],
        ground_from=0.660,
        shapes=[
            ("circle", 0.42, 0.590, 0.105, (255, 236, 168), (255, 205, 120)),
            ("ellipse", 0.22, 0.485, 0.105, 0.030, (255, 226, 205), (255, 200, 175)),
            ("ellipse", 0.60, 0.462, 0.115, 0.033, (255, 222, 208), (255, 198, 180)),
            ("wave", 0.0, 0.688, 0, (74, 108, 158), None),
            ("wave", 0.0, 0.715, 0, (66, 98, 148), None),
        ],
    )


def scene_night():
    """夜城：月亮与楼群落在取景窗内。"""
    rnd = random.Random(7)
    stars = [("dot", rnd.uniform(0.17, 0.67), rnd.uniform(0.33, 0.66),
              rnd.uniform(0.0022, 0.0040)) for _ in range(22)]
    towers = []
    x = 0.03
    while x < 0.97:
        wd = rnd.uniform(0.042, 0.072)
        top = rnd.uniform(0.52, 0.64)
        towers.append((x, top, min(wd, 0.97 - x), 1.0))
        x += wd + rnd.uniform(0.008, 0.018)
    return dict(
        name="night",
        sky=[(0.00, (28, 38, 74)), (0.40, (22, 33, 62)),
             (0.68, (34, 48, 84)), (1.00, (18, 26, 48))],
        ground=[],
        ground_from=1.01,
        shapes=[
            ("circle", 0.58, 0.487, 0.062, (255, 248, 214), None),
        ] + stars + [("tower",) + t for t in towers],
    )


def scene_forest():
    """森林：树干与树冠落在取景窗内。"""
    trees = [("tree", 0.185, 0.545, 0.082), ("tree", 0.395, 0.520, 0.098),
             ("tree", 0.610, 0.550, 0.078)]
    return dict(
        name="forest",
        sky=[(0.00, (214, 236, 186)), (0.35, (190, 224, 160)),
             (0.62, (166, 210, 142)), (1.00, (140, 190, 126))],
        ground=[(0.700, (120, 172, 108)), (1.00, (98, 148, 92))],
        ground_from=0.700,
        shapes=trees + [("ellipse", 0.165, 0.492, 0.075, 0.026, (236, 246, 210), None),
                        ("ellipse", 0.665, 0.520, 0.070, 0.024, (232, 244, 206), None)],
    )


# ---------------------------------------------------------------------------
# painter A：实拍风格
# ---------------------------------------------------------------------------
def paint_photo(scene, canvas_w, canvas_h, rect):
    T, s = make_T(canvas_w, canvas_h, rect)
    im = Image.new("RGB", (canvas_w, canvas_h), (255, 255, 255))
    d = ImageDraw.Draw(im)

    vgradient(d, canvas_w, canvas_h, scene["sky"])
    if scene["ground"]:
        _paint_ground(d, scene, canvas_w, canvas_h, rect)

    for sh in scene["shapes"]:
        _paint_shape_photo(d, sh, T, s, canvas_w, canvas_h)

    # 轻微柔化，去掉硬边，更像照片
    return im.filter(ImageFilter.GaussianBlur(1.1))


def _paint_ground(d, scene, cw, ch, rect):
    _, y0, _, rh = rect
    top_px = (scene["ground_from"] * H - y0) / rh * ch
    if top_px >= ch:
        return
    for y in range(max(0, int(top_px)), ch):
        v = (y / ch * rh + y0) / H
        d.line([(0, y), (cw, y)], fill=_sample(scene["ground"], v))


def _paint_shape_photo(d, sh, T, s, cw, ch):
    kind = sh[0]
    if kind == "circle":
        _, U, V, R, fill, _ = sh
        x, y = T(U, V)
        r = R * W * s          # 半径只按宽度换算，否则会画成竖椭圆
        d.ellipse([x - r, y - r, x + r, y + r], fill=fill)
    elif kind == "ellipse":
        _, U, V, RX, RY, fill, _ = sh
        x, y = T(U, V)
        d.ellipse([x - RX * W * s, y - RY * H * s,
                   x + RX * W * s, y + RY * H * s], fill=fill)
    elif kind == "dot":
        _, U, V, R = sh
        x, y = T(U, V)
        r = max(1.0, R * W * s)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(252, 246, 220))
    elif kind == "wave":
        _, U, V, _, fill, _ = sh
        _, y = T(0, V)
        for k in range(-1, 2):
            d.rectangle([0, y + k * 3 * s, cw, y + (k * 3 + 2) * s], fill=fill)
    elif kind == "rect":
        _, U, V, RW, BH = sh
        x0, y0 = T(U, V)
        x1, y1 = T(U + RW, min(V + BH, 1.0))
        d.rectangle([x0, y0, x1, y1], fill=(30, 40, 70))
    elif kind == "tower":
        _, U, V, RW, BH = sh
        x0, y0 = T(U, V)
        x1, y1 = T(U + RW, min(V + BH, 1.0))
        d.rectangle([x0, y0, x1, y1], fill=(24, 32, 58))
        # 窗户
        rnd = random.Random(int(U * 1000))
        step = 0.028 * H * s
        yy = y0 + step
        while yy < y1 - step:
            xx = x0 + step * 0.6
            while xx < x1 - step * 0.8:
                if rnd.random() > 0.45:
                    d.rectangle([xx, yy, xx + step * 0.42, yy + step * 0.5],
                                fill=(255, 214, 138))
                xx += step * 0.95
            yy += step * 1.05
    elif kind == "tree":
        _, U, V, R = sh
        x, y = T(U, V)
        trunk_w = R * 0.22 * W * s
        d.rectangle([x - trunk_w / 2, y, x + trunk_w / 2, y + 0.16 * H * s],
                    fill=(122, 88, 62))
        for k, (dy, rr) in enumerate([(0.0, 1.0), (-0.055, 0.78), (-0.105, 0.55)]):
            ry = R * rr * W * s
            cy = y - dy * H * s - ry * 0.35
            d.ellipse([x - ry, cy - ry * 0.92, x + ry, cy + ry * 0.92],
                      fill=lerp((96, 148, 86), (150, 196, 120), k / 2))


# ---------------------------------------------------------------------------
# painter B：手绘风格（平涂色块 + 深棕粗勾线 + 奶油纸底）
# ---------------------------------------------------------------------------
def paint_art(scene, canvas_w, canvas_h, rect):
    T, s = make_T(canvas_w, canvas_h, rect)
    im = Image.new("RGB", (canvas_w, canvas_h), PAPER)
    d = ImageDraw.Draw(im)

    # 背景只取 3 档色，做"平涂"而不是渐变
    sky0 = scene["sky"][0][1]
    sky1 = _sample(scene["sky"], 0.5)
    sky2 = scene["sky"][-1][1]
    bands = [(0.0, sky0), (0.33, sky1), (0.66, sky2)]
    _, y0, _, rh = rect
    for y in range(canvas_h):
        v = (y / canvas_h * rh + y0) / H
        d.line([(0, y), (canvas_w, y)], fill=_sample(bands, v))

    if scene["ground"]:
        top_px = (scene["ground_from"] * H - y0) / rh * canvas_h
        if top_px < canvas_h:
            gcol = scene["ground"][0][1]
            d.rectangle([0, max(0, int(top_px)), canvas_w, canvas_h], fill=gcol)

    lw = max(3, round(4.2 * s))     # 勾线宽度：窗口画布上约 8px
    for sh in scene["shapes"]:
        _paint_shape_art(d, sh, T, s, canvas_w, canvas_h, lw)

    # 叠一层奶油纸底，统一成手绘纸感
    im = Image.blend(im, Image.new("RGB", im.size, PAPER), 0.14)
    return im


def _paint_shape_art(d, sh, T, s, cw, ch, lw):
    kind = sh[0]
    if kind == "circle":
        _, U, V, R, _, _ = sh
        x, y = T(U, V)
        r = R * W * s
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 232, 150), outline=INK, width=lw)
    elif kind == "ellipse":
        _, U, V, RX, RY, fill, _ = sh
        x, y = T(U, V)
        d.ellipse([x - RX * W * s, y - RY * H * s, x + RX * W * s, y + RY * H * s],
                  fill=fill, outline=INK, width=lw)
    elif kind == "dot":
        _, U, V, R = sh
        x, y = T(U, V)
        r = max(2.0, R * W * s * 1.4)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 248, 214), outline=INK, width=max(2, lw // 2))
    elif kind == "wave":
        _, U, V, _, fill, _ = sh
        _, y = T(0, V)
        for k in range(-1, 2):
            d.line([(0, y + k * 5 * s), (cw, y + k * 5 * s)], fill=INK, width=max(3, lw - 1))
    elif kind == "rect":
        _, U, V, RW, BH = sh
        x0, y0 = T(U, V)
        x1, y1 = T(U + RW, min(V + BH, 1.0))
        d.rectangle([x0, y0, x1, y1], fill=(44, 56, 92), outline=INK, width=lw)
    elif kind == "tower":
        _, U, V, RW, BH = sh
        x0, y0 = T(U, V)
        x1, y1 = T(U + RW, min(V + BH, 1.0))
        d.rectangle([x0, y0, x1, y1], fill=(38, 48, 78), outline=INK, width=lw)
        rnd = random.Random(int(U * 1000))
        step = 0.030 * H * s
        yy = y0 + step
        while yy < y1 - step:
            xx = x0 + step * 0.6
            while xx < x1 - step * 0.8:
                if rnd.random() > 0.5:
                    d.rectangle([xx, yy, xx + step * 0.4, yy + step * 0.46],
                                fill=(255, 214, 138), outline=INK, width=max(2, lw // 2))
                xx += step * 0.98
            yy += step * 1.08
    elif kind == "tree":
        _, U, V, R = sh
        x, y = T(U, V)
        trunk_w = R * 0.24 * W * s
        d.rectangle([x - trunk_w / 2, y, x + trunk_w / 2, y + 0.16 * H * s],
                    fill=(150, 110, 76), outline=INK, width=lw)
        for k, (dy, rr) in enumerate([(0.0, 1.0), (-0.055, 0.78), (-0.105, 0.55)]):
            ry = R * rr * W * s
            cy = y - dy * H * s - ry * 0.35
            d.ellipse([x - ry, cy - ry * 0.92, x + ry, cy + ry * 0.92],
                      fill=lerp((112, 168, 100), (162, 206, 132), k / 2),
                      outline=INK, width=lw)


# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="生成演示场景素材（无真人画面）")
    ap.add_argument("--out", default="examples/assets")
    a = ap.parse_args()

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    for i, scene in enumerate([scene_sunset(), scene_night(), scene_forest()], 1):
        photo = paint_photo(scene, W, H, (0, 0, W, H))
        photo.save(out / f"{i}_photo.jpg", quality=90, subsampling=1)

        art = paint_art(scene, ART_W, ART_H, WIN)
        art.save(out / f"{i}_art.jpg", quality=92, subsampling=1)

        print(f"{i} {scene['name']}: photo {photo.size}  art {art.size}")


if __name__ == "__main__":
    main()
