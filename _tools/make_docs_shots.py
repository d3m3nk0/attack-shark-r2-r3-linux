"""Снимки для README: запускает r2gui в демо-режиме и обрезает рамку окна."""
import os
import subprocess
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SHOOT = os.path.join(HERE, "shoot_r2gui.py")
DOCS = os.path.join(ROOT, "r2-linux", "docs", "screenshots")
PY = sys.executable

SHOTS = [
    ("gui-home.png", ["--demo", "--demo-keyboard"]),
    ("gui-home-light.png", ["--demo", "--demo-keyboard", "--theme", "light"]),
    ("gui-home-en.png", ["--demo", "--demo-keyboard", "--lang", "en"]),
    ("gui-settings.png", ["--demo", "--demo-keyboard", "--page", "settings"]),
    ("gui-settings-light.png",
     ["--demo", "--demo-keyboard", "--page", "settings", "--theme", "light"]),
    ("gui-settings-en.png",
     ["--demo", "--demo-keyboard", "--page", "settings", "--lang", "en"]),
    ("gui-dpi.png", ["--demo", "--demo-keyboard", "--demo-model", "r3",
                     "--page", "dpi"]),
    ("gui-buttons.png", ["--demo", "--demo-keyboard", "--demo-model", "r3",
                         "--page", "buttons"]),
    ("gui-noaccess.png", ["--demo", "--demo-keyboard", "--demo-banner"]),
]


def main():
    os.makedirs(DOCS, exist_ok=True)
    for name, args in SHOTS:
        raw = os.path.join(DOCS, ".raw-" + name)
        result = subprocess.run([PY, SHOOT] + args + ["--out", raw],
                                capture_output=True, text=True,
                                encoding="utf-8", errors="replace")
        if not os.path.exists(raw):
            print("нет снимка", name, result.stdout[-200:])
            continue
        image = Image.open(raw)
        # слева PrintWindow добавляет чёрную полосу тени окна
        image = image.crop((8, 0, image.width, image.height))
        image.save(os.path.join(DOCS, name))
        os.unlink(raw)
        print("%-24s %dx%d" % (name, image.width, image.height))


if __name__ == "__main__":
    main()
