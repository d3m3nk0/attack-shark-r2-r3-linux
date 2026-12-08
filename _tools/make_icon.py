#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_icon.py — иконка приложения: наш кот на акцентной плашке.

Голова берётся из той же картинки, что и большой маскот (make_mascot.py),
поэтому на иконке именно тот кот d3m3nk0: уши, бакенбарды, форма головы,
янтарные глаза. Силуэт заливается тёмным INK и слегка приоткрывается
морфологией — усы и шерстинки по краю на 16 px превращались бы в шум.

Иконка нужна в трёх местах:
  * окно и диалоги (r2gui.py берёт icons/r2cat-64.png),
  * меню и рабочий стол Linux (r2shortcut.py, desktop.sh, install.sh),
  * папка/ярлык на Windows (icons/r2cat.ico).

Голова и глаза ищутся в долях от вырезанного кота, так что после замены
картинки (make_mascot.py --source …) иконка пересобирается из новой головы:

    python _tools/make_icon.py
    python _tools/make_icon.py --source "C:\\путь\\новый-кот.png"
"""

import argparse
import math
import os
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make_mascot as mm  # noqa: E402

OUT = os.path.join(os.path.dirname(HERE), "r2-linux", "icons")

S = 1024
RADIUS = 226
ACCENT_TOP = (240, 92, 74)     # #f05c4a
ACCENT_BOT = (176, 42, 32)     # #b02a20
INK = (17, 19, 26)
EYE_AMBER = (255, 178, 84)
EYE_PUPIL = (26, 17, 12)
EYE_PUPIL_RX = 0.30            # доля от полуоси глаза
EYE_PUPIL_RY = 0.80

# Куда ставим голову на плашке: высота головы в пикселях иконки, а верх — в
# долях плашки. Грудь уходит за нижний край, чтобы силуэт не обрывался
# ровной линией посреди плашки.
HEAD_PX_H = 914
TOP_REL = 0.1465


def rounded(size, radius):
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [0, 0, size - 1, size - 1], radius=radius, fill=255)
    return mask


def gradient(size):
    grad = Image.new("RGBA", (size, size))
    draw = ImageDraw.Draw(grad)
    for y in range(size):
        t = y / (size - 1)
        color = tuple(int(ACCENT_TOP[i] + (ACCENT_BOT[i] - ACCENT_TOP[i]) * t)
                      for i in range(3))
        draw.line([(0, y), (size, y)], fill=color + (255,))
    return grad


def tile():
    base = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    base.paste(gradient(S), (0, 0), rounded(S, RADIUS))
    return base


def _placement(head):
    """Куда ставить голову: по центру плашки, верх — TOP_REL."""
    head_w, head_h = head[2] - head[0], head[3] - head[1]
    scale = HEAD_PX_H / float(head_h)
    left = (S - head_w * scale) / 2.0
    return scale, left, S * TOP_REL


def _screen(x, y, head, scale, left, top):
    """Координаты вырезанного кота → пиксели иконки."""
    return (left + (x - head[0]) * scale, top + (y - head[1]) * scale)


def _oval_points(cx, cy, rx, ry, angle):
    rad = math.radians(angle)
    points = []
    for i in range(64):
        t = 2 * math.pi * i / 64
        x, y = rx * math.cos(t), ry * math.sin(t)
        points.append((cx + x * math.cos(rad) - y * math.sin(rad),
                       cy + x * math.sin(rad) + y * math.cos(rad)))
    return points


def cat_layer():
    _, alpha = mm._cat_cutout()
    head = mm.head_crop()
    scale, left, top = _placement(head)
    crop = alpha.crop(head)
    # мягкое сглаживание контура: усы и шерстинки по краю на 16 px — шум
    crop = crop.point(lambda v: 255 if v > 128 else 0)
    crop = crop.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(3))
    crop = crop.filter(ImageFilter.GaussianBlur(5)).point(
        lambda v: 255 if v > 128 else 0)
    size = (int(round(crop.width * scale)), int(round(crop.height * scale)))
    crop = crop.resize(size, Image.LANCZOS).filter(ImageFilter.GaussianBlur(1.0))

    layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    layer.paste(Image.new("RGBA", size, INK + (255,)), (int(round(left)),
                                                        int(round(top))), crop)

    draw = ImageDraw.Draw(layer)
    for cx, cy, rx, ry, angle in mm.eye_boxes():
        sx, sy = _screen(cx, cy, head, scale, left, top)
        draw.polygon(_oval_points(sx, sy, rx * scale, ry * scale, angle),
                     fill=EYE_AMBER + (255,))
        draw.polygon(_oval_points(sx, sy, rx * EYE_PUPIL_RX * scale,
                                  ry * EYE_PUPIL_RY * scale, angle),
                     fill=EYE_PUPIL + (255,))
        gx, gy = sx - rx * 0.42 * scale, sy - ry * 0.42 * scale
        r = ry * 0.30 * scale
        draw.ellipse([gx - r, gy - r, gx + r, gy + r], fill=(255, 255, 255, 240))

    # не вылезать за скруглённые углы плашки
    layer.putalpha(ImageChops.multiply(layer.getchannel("A"),
                                       rounded(S, RADIUS)))
    return layer


def build():
    return Image.alpha_composite(tile(), cat_layer())


def main(argv=None):
    parser = argparse.ArgumentParser(description="Собрать иконку из головы кота.")
    parser.add_argument("--source", help="картинка с котом (по умолчанию "
                        "cat-source.png рядом с make_mascot.py)")
    args = parser.parse_args(argv)

    if args.source:
        mm.SOURCE = os.path.abspath(args.source)
        mm._cat_cutout.cache_clear()

    os.makedirs(OUT, exist_ok=True)
    master = build()

    for size in (512, 256, 128, 96, 64, 48, 42, 32, 24, 16):
        master.resize((size, size), Image.LANCZOS).save(
            os.path.join(OUT, "r2cat-%d.png" % size))
    master.resize((512, 512), Image.LANCZOS).save(os.path.join(OUT, "r2cat.png"))

    master.resize((256, 256), Image.LANCZOS).save(
        os.path.join(OUT, "r2cat.ico"),
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64),
               (128, 128), (256, 256)])

    for name in sorted(os.listdir(OUT)):
        if name.startswith("r2cat"):
            path = os.path.join(OUT, name)
            print("%-18s %7d B" % (name, os.path.getsize(path)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
