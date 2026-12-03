#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把人像照片合成为 1080x1920 的竖屏背景，并保证「取景窗里正好是脸」。

为什么需要这一步：
  竖版人像里头部在画面上方（约 25%~30%），而相机卡片的取景窗在画面
  55.6% 处 —— 直接把照片 cover 到 9:16，窗口必然对着脖子/胸口。
  强行放大到窗口对准脸，又要 3~4 倍缩放，低分辨率照片会糊成一片。

做法：
  1) 底图 = 同一张照片 cover 后重度虚化 + 压暗（模拟景深）；
  2) 人像层 = 照片按接近 1:1 的原生比例摆放，让头部中心正对取景窗中心；
  3) 人像层四边羽化，边缘融进虚化底图，读起来像浅景深而不是拼接。

用法：
  python compose_bg.py --photo a.jpg --out bg1.jpg
  python compose_bg.py --photo a.jpg --out bg1.jpg --head 0.56,0.24,0.46
  （--head 是头部的 cx,cy,h，均为相对照片宽/高的 0~1 比例；不给就用默认）

取景窗几何必须与 stage.css / stage.html 一致，改动请同步三处。
"""
import argparse
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageEnhance

W, H = 1080, 1920

# ---- 卡片与取景窗（与 stage.css 严格一致，改一处要三处一起改）----
CARD_W = 0.84 * W
CARD_H = CARD_W * 980 / 1000
CARD_X = (W - CARD_W) / 2
CARD_Y = (H - CARD_H) / 2
WIN_X = round(CARD_X + 0.086 * CARD_W)
WIN_Y = round(CARD_Y + 0.34286 * CARD_H)
WIN_W = round(0.65 * CARD_W)
WIN_H = round(0.55612 * CARD_H)
WIN_CX = WIN_X + WIN_W / 2
WIN_CY = WIN_Y + WIN_H / 2


def cover(im, w, h):
    sw, sh = im.size
    s = max(w / sw, h / sh)
    nw, nh = max(w, round(sw * s)), max(h, round(sh * s))
    im = im.resize((nw, nh), Image.LANCZOS)
    return im.crop(((nw - w) // 2, (nh - h) // 2, (nw - w) // 2 + w, (nh - h) // 2 + h))


def stretch_backdrop(person, box, blur=60, frac=0.012):
    """把主体层的四周像素向外拉伸，做成与主体同色的背景。

    比「整图放大再虚化」好：不会在画面上方多出一个巨大的虚化人脸，
    主体边缘的颜色也能自然延续出去，看不到拼接痕迹。
    拉伸条带取 1.2%（近似细线）：太宽反而会把头发/轮廓抹成突兀的鬼影。
    """
    x0, y0, pw, ph = box
    W2, H2 = W, H
    canvas = Image.new("RGB", (W2, H2), (0, 0, 0))
    canvas.paste(person, (x0, y0))
    x1, y1 = x0 + pw, y0 + ph

    bw = max(1, int(pw * frac))
    bh = max(1, int(ph * frac))

    if y0 > 0:      # 上
        canvas.paste(person.crop((0, 0, pw, bh)).resize((pw, y0), Image.BILINEAR), (x0, 0))
    if y1 < H2:     # 下
        canvas.paste(person.crop((0, ph - bh, pw, ph)).resize((pw, H2 - y1), Image.BILINEAR), (x0, y1))
    if x0 > 0:      # 左
        canvas.paste(person.crop((0, 0, bw, ph)).resize((x0, ph), Image.BILINEAR), (0, y0))
    if x1 < W2:     # 右
        canvas.paste(person.crop((pw - bw, 0, pw, ph)).resize((W2 - x1, ph), Image.BILINEAR), (x1, y0))
    # 四角用对应的角块铺满
    if x0 > 0 and y0 > 0:
        canvas.paste(person.crop((0, 0, bw, bh)).resize((x0, y0), Image.BILINEAR), (0, 0))
    if x1 < W2 and y0 > 0:
        canvas.paste(person.crop((pw - bw, 0, pw, bh)).resize((W2 - x1, y0), Image.BILINEAR), (x1, 0))
    if x0 > 0 and y1 < H2:
        canvas.paste(person.crop((0, ph - bh, bw, ph)).resize((x0, H2 - y1), Image.BILINEAR), (0, y1))
    if x1 < W2 and y1 < H2:
        canvas.paste(person.crop((pw - bw, ph - bh, pw, ph)).resize((W2 - x1, H2 - y1), Image.BILINEAR), (x1, y1))

    return canvas.filter(ImageFilter.GaussianBlur(blur))


def add_grain(im, amount=0.035):
    """补一点颗粒，消掉大面积渐变上的色带"""
    noise = Image.effect_noise(im.size, 22).convert("RGB")
    return Image.blend(im, noise, amount)


def compose(photo, out, head=(0.5, 0.30, 0.45), blur=46, feather=60,
            target_head=430, dim=0.78, backdrop="stretch"):
    """head=(cx, cy, h) 头部在照片里的相对位置与高度比例"""
    src = Image.open(photo).convert("RGB")
    cx_r, cy_r, h_r = head

    # 1) 人像层：按原生比例缩放，头部中心对准取景窗中心
    scale = target_head / max(h_r * src.size[1], 1)
    pw, ph = round(src.size[0] * scale), round(src.size[1] * scale)
    person = src.resize((pw, ph), Image.LANCZOS)
    x0 = round(WIN_CX - cx_r * pw)
    y0 = round(WIN_CY - cy_r * ph)
    box = (x0, y0, pw, ph)

    # 2) 底图
    if backdrop == "stretch":
        canvas = stretch_backdrop(person, box, blur=max(blur, 75))
    else:
        canvas = cover(src, W, H).filter(ImageFilter.GaussianBlur(blur))
    canvas = ImageEnhance.Brightness(canvas).enhance(dim)
    canvas = ImageEnhance.Color(canvas).enhance(0.9)

    # 3) 羽化：四边渐变，边缘融进背景
    mask = Image.new("L", (pw, ph), 0)
    inset = max(1, min(feather, pw // 3, ph // 3))
    ImageDraw.Draw(mask).rectangle(
        (inset, inset, pw - inset, ph - inset), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(inset * 0.75))

    layer = Image.new("RGB", (W, H), (0, 0, 0))
    full = Image.new("L", (W, H), 0)
    layer.paste(person, (x0, y0))
    full.paste(mask, (x0, y0))
    canvas = Image.composite(layer, canvas, full)

    # 4) 整体压一层暗角，让卡片更跳
    vig = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(vig)
    d.ellipse((-W * 0.25, -H * 0.18, W * 1.25, H * 1.18), fill=255)
    vig = vig.filter(ImageFilter.GaussianBlur(220)).point(lambda v: 255 - int(v * 0.42))
    canvas = Image.composite(canvas, ImageEnhance.Brightness(canvas).enhance(0.72), vig)
    canvas = add_grain(canvas)

    canvas.save(out, quality=94, subsampling=1)
    return dict(out=out, person=list(box), scale=round(scale, 3))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--photo", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--head", default="0.5,0.30,0.45",
                    help="头部 cx,cy,h（相对比例），默认 0.5,0.30,0.45")
    ap.add_argument("--blur", type=int, default=46)
    ap.add_argument("--feather", type=int, default=60)
    ap.add_argument("--target-head", type=int, default=430,
                    help="头部在成片里的目标高度（px），窗口高 %d" % WIN_H)
    ap.add_argument("--dim", type=float, default=0.78)
    ap.add_argument("--backdrop", choices=("stretch", "blur"), default="stretch",
                    help="stretch=边缘延展（默认，不会出现第二张虚化脸）；blur=整图放大虚化")
    a = ap.parse_args()
    head = tuple(float(v) for v in a.head.split(","))
    if len(head) != 3:
        sys.exit("--head 需要三个数：cx,cy,h")
    info = compose(a.photo, a.out, head, a.blur, a.feather, a.target_head, a.dim, a.backdrop)
    print("compose ok:", info)


if __name__ == "__main__":
    main()
