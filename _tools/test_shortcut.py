#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_shortcut.py — проверка r2shortcut.py без Linux-машины.

Подменяет HOME/XDG_DATA_HOME на временный каталог и притворяется Linux:
ярлык, иконки и удаление должны отработать на обычном Windows-Python.
"""

import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "r2-linux"))

import r2shortcut  # noqa: E402


def main():
    root = tempfile.mkdtemp(prefix="r2shortcut-")
    home = os.path.join(root, "home")
    data = os.path.join(home, ".local", "share")
    desktop = os.path.join(home, "Desktop")
    os.makedirs(desktop)

    os.environ["HOME"] = home
    os.environ["USERPROFILE"] = home
    os.environ["XDG_DATA_HOME"] = data
    os.environ["XDG_CONFIG_HOME"] = os.path.join(home, ".config")
    os.environ.pop("DESKTOP", None)
    r2shortcut.sys.platform = "linux"            # притворяемся Mint
    r2shortcut._capture = lambda *_a, **_k: ""   # xdg-user-dir отсутствует

    assert r2shortcut.desktop_dir() == os.path.join(home, "Desktop")

    notes = r2shortcut.install()
    assert notes, "install() должен вернуть отчёт"

    menu = os.path.join(data, "applications", "r2gui.desktop")
    desk = os.path.join(desktop, "r2gui.desktop")
    icon = os.path.join(data, "icons", "hicolor", "256x256", "apps", "r2cat.png")

    for path in (menu, desk, icon):
        assert os.path.exists(path), path
    if os.name != "nt":            # Windows не умеет бит execute
        assert os.stat(menu).st_mode & 0o777 == 0o755
        assert os.stat(desk).st_mode & 0o777 == 0o755

    text = open(menu, encoding="utf-8").read()
    for needle in ("[Desktop Entry]", "Icon=r2cat", "r2gui.py",
                   "StartupWMClass=R2gui", "Categories=Settings;"):
        assert needle in text, needle
    exec_line = [line for line in text.splitlines() if line.startswith("Exec=")][0]
    assert '"' in exec_line, exec_line
    assert os.path.exists(r2shortcut.GUI)

    state = r2shortcut.status()
    assert state["menu"] and state["desktop"] and state["icons"], state

    gone = r2shortcut.remove()
    assert len(gone) == 2, gone
    assert not os.path.exists(menu) and not os.path.exists(desk)
    assert os.path.exists(icon), "иконки при удалении ярлыка не трогаем"

    # авто-установка при первом запуске: чистый HOME, обычный пользователь
    fresh = os.path.join(root, "home2")
    os.environ["HOME"] = fresh
    os.environ["USERPROFILE"] = fresh
    os.environ["XDG_DATA_HOME"] = os.path.join(fresh, ".local", "share")
    os.makedirs(os.path.join(fresh, "Desktop"))
    if not hasattr(os, "geteuid"):
        os.geteuid = lambda: 1000          # на Windows этой функции нет
    notes = r2shortcut.auto_install()
    assert notes, "auto_install() должен создать ярлыки в чистом HOME"
    auto_menu = os.path.join(fresh, ".local", "share", "applications",
                             "r2gui.desktop")
    assert os.path.exists(auto_menu), auto_menu
    assert os.path.exists(os.path.join(fresh, "Desktop", "r2gui.desktop"))

    print("OK: ярлык, иконки, статус, удаление и авто-установка работают")
    print("Exec:", exec_line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
