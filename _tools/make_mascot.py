#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_mascot.py — кот для окна программы: берём оригинал d3m3nk0.

Исходник — рисованный чёрный кот (cat-source.png, лежал на «шахматке»).
Из него вырезается силуэт по светимости, поле «шахматки» убирается с
мягким краем, поэтому шерсть и усы остаются живыми, а не обведёнными.

Дальше два варианта под тему:
  * светлая тема — кот как есть, чёрный, с мягкой тенью у пола;
  * тёмная тема — тот же кот, но шерсть поднята в светлом, глаза остаются
    янтарными, а вокруг силуэта идёт мягкое свечение, иначе чёрный кот
    утонул бы в фоне.

Вокруг кота остаётся широкое поле: свечение и тень у пола должны гаснуть
сами, а не обрываться краем картинки. Готовые PNG «впечатаны» в цвет
поверхности (bg/panel): Tk на Windows не смешивает альфу с фоном виджета.

Заменить кота на другого — одна команда (см. README, «Как заменить кота»):

    python _tools/make_mascot.py --source "C:\\путь\\новый-кот.png"

    python _tools/make_mascot.py            # пересобрать из cat-source.png
    python _tools/make_mascot.py --preview  # + контактный лист для проверки
"""

import argparse
import functools
import os
import shutil
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter

try:                              # консоль Windows любит cp1252/cp866
    sys.stdout.reconfigure(errors="replace")
except (AttributeError, ValueError):
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "r2-linux", "icons")
SOURCE = os.path.join(HERE, "cat-source.png")

SIZES = (560, 420, 300, 180)

# Цвета фона окна (совпадают с r2theme): кота «впечатываем» в поверхность.
SURFACES = {
    "bg": {"dark": (14, 16, 20), "light": (242, 244, 249)},
    "panel": {"dark": (21, 24, 32), "light": (255, 255, 255)},
}

ART_H = 1250                      # мастер рисуем выше нужного и уменьшаем
MARGIN = 0.17                     # поля вокруг кота, доли ART_H: свечение гаснет
                                  # само, а не срезается краем картинки
HALO_PAD = 0.12                   # сколько места даём свечению (доли ART_H)
HALO_BLUR = 0.030
HALO_ALPHA = 0.32
HALO_MAX = 62

# «Ночной» подъём шерсти: светлее, но кот остаётся тёмным.
NIGHT_GAIN = 1.50
NIGHT_OFFSET = 18

# Голова и глаза — в долях от вырезанного кота, а не в пикселях: так они
# переезжают на другую картинку вместе с ней (make_icon.py берёт отсюда).
HEAD_REL = (0.3580, 0.0000, 0.9785, 0.5893)
EYES_REL = ((0.5894990, 0.2045061, 0.0429594, 0.0216638, -8.0),
            (0.7637232, 0.2045061, 0.0429594, 0.0216638, 8.0))


def _open_source(path):
    if not os.path.exists(path):
        raise SystemExit("нет исходника: %s" % path)
    img = Image.open(path)
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        flat = Image.new("RGB", img.size, (255, 255, 255))
        flat.paste(img, mask=img.split()[-1])
        img = flat
    return img.convert("RGB")


@functools.lru_cache(maxsize=1)
def _cat_cutout():
    """Силуэт из исходника: RGB + альфа по светимости, без «шахматки»."""
    img = _open_source(SOURCE)
    light = img.convert("L")
    # фон «шахматки» светлее 200, шерсть темнее 105 — между ними мягкий край
    alpha = light.point(lambda v: 255 if v < 105 else
                        (0 if v > 178 else int((178 - v) * 255 / 73)))
    # рамку картинки отрезаем
    frame = max(2, min(16, min(img.width, img.height) // 20))
    alpha = alpha.crop((frame, frame, img.width - frame, img.height - frame))
    img = img.crop((frame, frame, img.width - frame, img.height - frame))
    bbox = alpha.getbbox()
    if bbox is None:
        raise SystemExit("на картинке не нашлось тёмного кота: фон должен быть "
                         "светлым, как в оригинале")
    alpha = alpha.crop(bbox).filter(ImageFilter.MedianFilter(3))
    img = img.crop(bbox)
    alpha = alpha.point(lambda v: 0 if v < 45 else (255 if v > 220 else v))
    bbox = alpha.getbbox()
    alpha = alpha.crop(bbox).filter(ImageFilter.GaussianBlur(0.5))
    img = img.crop(bbox)
    return img, alpha


def cat_size():
    return _cat_cutout()[0].size


def head_crop():
    """Рамка головы в координатах вырезанного кота."""
    w, h = cat_size()
    x0, y0, x1, y1 = HEAD_REL
    return (int(round(x0 * w)), int(round(y0 * h)),
            int(round(x1 * w)), int(round(y1 * h)))


def eye_boxes():
    """Глаза: центр, полуоси и наклон в координатах вырезанного кота."""
    w, h = cat_size()
    return tuple((int(round(cx * w)), int(round(cy * h)), rx * w, ry * h, angle)
                 for cx, cy, rx, ry, angle in EYES_REL)


def _eyes_mask(rgb):
    r, g, b = rgb.split()
    mx = ImageChops.lighter(ImageChops.lighter(r, g), b)
    mn = ImageChops.darker(ImageChops.darker(r, g), b)
    return ImageChops.subtract(mx, mn).point(lambda v: 255 if v > 35 else 0)


def _night(rgb, eyes):
    light = rgb.convert("L").point(
        [min(255, int(i * NIGHT_GAIN + NIGHT_OFFSET)) for i in range(256)])
    img = Image.merge("RGB", (light, light, light))
    img = Image.blend(img, Image.new("RGB", rgb.size, (18, 20, 28)), 0.12)
    return Image.composite(rgb, img, eyes)


def _master(theme, surface):
    rgb, alpha = _cat_cutout()
    eyes = _eyes_mask(rgb)
    if theme == "dark":
        rgb = _night(rgb, eyes)

    art_w = int(round(ART_H * rgb.width / float(rgb.height)))
    art = Image.merge("RGBA", rgb.split() + (alpha,)).resize(
        (art_w, ART_H), Image.LANCZOS)

    margin = int(round(ART_H * MARGIN))
    width, height = art_w + 2 * margin, ART_H + 2 * margin
    bg = SURFACES[surface][theme]
    canvas = Image.new("RGBA", (width, height), bg + (255,))

    # тень у пола: светлая поверхность — тёмная, тёмная — почти не видна
    shadow = Image.new("L", (width, height), 0)
    sd = ImageDraw.Draw(shadow)
    cx, cy = width / 2.0, margin + ART_H
    rx, ry = art_w * 0.36, ART_H * 0.022
    sd.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=255)
    shadow = shadow.filter(ImageFilter.GaussianBlur(ART_H * 0.018))
    shade = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    shade.putalpha(shadow.point(lambda v: min(70, v // 2) if theme == "light"
                                else min(40, v // 4)))
    canvas = Image.alpha_composite(canvas, shade)

    # свечение вокруг кота — только для тёмной темы. Считаем его на холсте
    # с запасом, иначе blur упирается в край картинки и даёт светлый
    # прямоугольник с резкими краями.
    if theme == "dark":
        pad = int(round(ART_H * HALO_PAD))
        glow_alpha = Image.new("L", (art_w + 2 * pad, ART_H + 2 * pad), 0)
        glow_alpha.paste(art.getchannel("A"), (pad, pad))
        glow_alpha = glow_alpha.filter(
            ImageFilter.GaussianBlur(ART_H * HALO_BLUR)).point(
            lambda v: min(HALO_MAX, int(v * HALO_ALPHA)))
        halo = Image.new("RGBA", glow_alpha.size, (255, 255, 255, 0))
        halo.putalpha(glow_alpha)
        canvas.alpha_composite(halo, (margin - pad, margin - pad))

    canvas.alpha_composite(art, (margin, margin))
    return canvas


def _preview(images):
    """Контактный лист 2×2: видно, что поле вокруг кота чистое."""
    cell = (520, 520)
    sheet = Image.new("RGB", (cell[0] * 2 + 24, cell[1] * 2 + 24), (90, 92, 96))
    order = [("dark", "bg"), ("dark", "panel"),
             ("light", "bg"), ("light", "panel")]
    for index, key in enumerate(order):
        art = images[key].copy()
        art.thumbnail((cell[0] - 16, cell[1] - 16), Image.LANCZOS)
        x = 8 + (index % 2) * (cell[0] + 8)
        y = 8 + (index // 2) * (cell[1] + 8)
        sheet.paste(art, (x + (cell[0] - art.width) // 2,
                          y + (cell[1] - art.height) // 2))
    path = os.path.join(HERE, "mascot-preview.png")
    sheet.save(path, optimize=True)
    print("контактный лист: %s" % path)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Собрать кота для окна из картинки.")
    parser.add_argument("--source", help="картинка с котом (по умолчанию "
                        "cat-source.png рядом с этим скриптом)")
    parser.add_argument("--save-source", action="store_true",
                        help="запомнить новую картинку как cat-source.png")
    parser.add_argument("--preview", action="store_true",
                        help="ещё и контактный лист mascot-preview.png")
    parser.add_argument("--only", choices=("dark", "light"),
                        help="собрать только одну тему")
    args = parser.parse_args(argv)

    global SOURCE
    if args.source:
        SOURCE = os.path.abspath(args.source)
        if args.save_source:
            target = os.path.join(HERE, "cat-source.png")
            if os.path.abspath(target) != SOURCE:
                shutil.copyfile(SOURCE, target)
                print("исходник сохранён: cat-source.png")
            SOURCE = target
        _cat_cutout.cache_clear()

    os.makedirs(OUT, exist_ok=True)
    images = {}
    for theme in SURFACES["bg"]:
        if args.only and theme != args.only:
            continue
        for surface in SURFACES:
            images[(theme, surface)] = _master(theme, surface)

    for (theme, surface), master in images.items():
        for height in SIZES:
            width = int(round(height * master.width / float(master.height)))
            art = master.resize((width, height), Image.LANCZOS)
            path = os.path.join(OUT, "r2mascot-%s-%s-%d.png"
                                % (theme, surface, height))
            art.convert("RGB").save(path, optimize=True)
            print("%-32s %6dx%-4d %7d B" % (
                os.path.basename(path), width, height,
                os.path.getsize(path)))

    if args.preview:
        if len(images) == 4:
            _preview(images)
        else:
            print("контактный лист: нужны обе темы, без --only")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
