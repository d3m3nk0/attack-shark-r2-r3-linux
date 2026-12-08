#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""r2shortcut.py — ярлык конфигуратора: меню приложений и рабочий стол.

Одна команда — и кот появляется в меню «Программы» и на рабочем столе:

    python3 r2shortcut.py                 # меню + рабочий стол
    python3 r2shortcut.py --menu-only     # только меню
    python3 r2shortcut.py --desktop-only  # только рабочий стол
    python3 r2shortcut.py --remove        # убрать ярлыки
    python3 r2shortcut.py --status        # что уже стоит

Пишет только в домашний каталог и ничего не просит у root:

    ~/.local/share/icons/hicolor/<N>x<N>/apps/r2cat.png
    ~/.local/share/applications/r2gui.desktop
    <рабочий стол>/r2gui.desktop      (каталог из xdg-user-dir DESKTOP)

Ярлык ссылается на r2gui.py в этой же папке, поэтому после переноса папки
его нужно создать заново — за этим следит кнопка в окне программы.
"""

import argparse
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GUI = os.path.join(HERE, "r2gui.py")
ICON_DIR = os.path.join(HERE, "icons")
APP_ID = "r2gui"
ENTRY = APP_ID + ".desktop"
ICON_SIZES = (16, 24, 32, 48, 64, 128, 256, 512)


# --------------------------------------------------------------- служебное

def _run(args, timeout=15):
    """Тихая команда: нужна только ради побочного эффекта."""
    try:
        return subprocess.run(args, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL,
                              timeout=timeout, check=False).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _capture(args, timeout=10):
    try:
        done = subprocess.run(args, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, timeout=timeout,
                              check=False, text=True)
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


def _home():
    return os.path.expanduser("~")


def _data_home():
    return os.environ.get("XDG_DATA_HOME") or os.path.join(
        _home(), ".local", "share")


def desktop_dir():
    """Каталог рабочего стола (у Mint с русским языком — «Рабочий стол»)."""
    found = _capture(["xdg-user-dir", "DESKTOP"])
    if found and os.path.normpath(found) != os.path.normpath(_home()):
        return found
    return os.path.join(_home(), "Desktop")


def _python():
    """Интерпретатор, которым запускать окно: тот же, что и сейчас."""
    exe = sys.executable or ""
    if exe and os.path.basename(exe).lower().startswith("python"):
        return exe
    return shutil.which("python3") or "python3"


def _quote(arg):
    """Значение для Exec=: кавычки, если есть пробелы."""
    if not any(ch in arg for ch in ' \t"\'\\$`'):
        return arg
    return '"' + arg.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _entry_text():
    python = _python()
    lines = [
        "[Desktop Entry]",
        "Type=Application",
        "Version=1.5",
        "Name=Attack Shark R2",
        "Name[ru]=ATTACK SHARK R2",
        "GenericName=Mouse configurator",
        "GenericName[ru]=Конфигуратор мыши",
        "Comment=ATTACK SHARK R2 / R3 settings without the vendor driver",
        "Comment[ru]=Настройка мыши ATTACK SHARK R2 / R3 без фирменного драйвера",
        "Exec=%s %s" % (_quote(python), _quote(GUI)),
        "TryExec=%s" % python,
        "Path=%s" % HERE,
        "Icon=r2cat",
        "Terminal=false",
        "Categories=Settings;HardwareSettings;",
        "Keywords=mouse;dpi;hidraw;attack;shark;r2;r3;",
        "StartupNotify=true",
        "StartupWMClass=R2gui",
        "",
    ]
    return "\n".join(lines)


def _write(path, text, mode=0o755):
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    temp = path + ".tmp"
    with open(temp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    os.chmod(temp, mode)
    os.replace(temp, path)


# ------------------------------------------------------------------ иконки

def install_icons():
    """PNG 16…512 в hicolor: тогда Icon=r2cat находится по имени."""
    written = []
    for size in ICON_SIZES:
        name = "r2cat.png" if size == 512 else "r2cat-%d.png" % size
        source = os.path.join(ICON_DIR, name)
        if not os.path.exists(source):
            continue
        target = os.path.join(_data_home(), "icons", "hicolor",
                              "%dx%d" % (size, size), "apps", "r2cat.png")
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(source, target)
        os.chmod(target, 0o644)
        written.append(target)
    return written


# ------------------------------------------------------------------ ярлыки

def install_menu():
    path = os.path.join(_data_home(), "applications", ENTRY)
    _write(path, _entry_text())
    return path


def install_desktop():
    folder = desktop_dir()
    path = os.path.join(folder, ENTRY)
    _write(path, _entry_text())
    # Cinnamon и GNOME показывают «нет доверия», пока ярлык не отмечен.
    if shutil.which("gio"):
        _run(["gio", "set", path, "metadata::trusted", "true"])
    return path


def refresh():
    apps = os.path.join(_data_home(), "applications")
    if shutil.which("update-desktop-database"):
        _run(["update-desktop-database", apps])
    icons = os.path.join(_data_home(), "icons", "hicolor")
    if shutil.which("gtk-update-icon-cache"):
        _run(["gtk-update-icon-cache", "-f", "-t", icons])


def install(menu=True, desktop=True):
    """Создать ярлыки. Возвращает список строк — что и куда положено."""
    if not sys.platform.startswith("linux"):
        raise RuntimeError("ярлыки .desktop нужны только на Linux")

    notes = []
    icons = install_icons()
    if not icons:
        raise RuntimeError("нет иконок в %s" % ICON_DIR)
    notes.append("иконки: %s (16…512)" % os.path.join(
        _data_home(), "icons", "hicolor"))

    if menu:
        notes.append("меню: %s" % install_menu())
    if desktop:
        notes.append("рабочий стол: %s" % install_desktop())

    refresh()

    # если есть валидатор — пусть скажет, что ярлык корректен
    if shutil.which("desktop-file-validate"):
        target = os.path.join(_data_home(), "applications", ENTRY)
        result = subprocess.run(["desktop-file-validate", target],
                                stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True,
                                timeout=15, check=False)
        if result.returncode != 0:
            notes.append("проверка ярлыка: %s" % result.stdout.strip())
    return notes


def remove():
    removed = []
    for path in (os.path.join(_data_home(), "applications", ENTRY),
                 os.path.join(desktop_dir(), ENTRY)):
        try:
            os.remove(path)
            removed.append(path)
        except OSError:
            pass
    refresh()
    return removed


def status():
    local_menu = os.path.join(_data_home(), "applications", ENTRY)
    system = any(os.path.exists(os.path.join(folder, ENTRY)) for folder in
                 ("/usr/local/share/applications", "/usr/share/applications"))
    return {
        "menu": os.path.exists(local_menu) or system,
        "menu_local": os.path.exists(local_menu),
        "system": system,
        "desktop": os.path.exists(os.path.join(desktop_dir(), ENTRY)),
        "icons": os.path.exists(os.path.join(
            _data_home(), "icons", "hicolor", "256x256", "apps", "r2cat.png")),
        "desktop_dir": desktop_dir(),
    }


def auto_install():
    """Первый запуск из папки: ярлыки создаются сами.

    Не трогаем систему (там уже есть ярлык от install.sh), root и Windows.
    Возвращает список строк или None, если ставить нечего.
    """
    if not sys.platform.startswith("linux"):
        return None
    if getattr(os, "geteuid", lambda: 0)() == 0:
        return None
    if os.path.abspath(HERE).startswith(("/usr/", "/opt/", "/snap/")):
        return None
    if not os.access(GUI, os.R_OK):
        return None
    try:
        return install()
    except (OSError, RuntimeError):
        return None


# ------------------------------------------------------------------- запуск

def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Ярлык ATTACK SHARK R2 в меню и на рабочем столе.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--menu-only", action="store_true",
                       help="только меню приложений")
    group.add_argument("--desktop-only", action="store_true",
                       help="только рабочий стол")
    group.add_argument("--remove", action="store_true", help="убрать ярлыки")
    group.add_argument("--status", action="store_true", help="что уже стоит")
    args = parser.parse_args(argv)

    try:
        if args.remove:
            gone = remove()
            print("Убрано: %d" % len(gone))
            for path in gone:
                print("  " + path)
            return 0
        if args.status:
            state = status()
            print("меню:        %s" % ("да" if state["menu"] else "нет"))
            print("рабочий стол: %s" % ("да" if state["desktop"] else "нет"))
            print("иконки:      %s" % ("да" if state["icons"] else "нет"))
            print("каталог:     %s" % state["desktop_dir"])
            return 0

        notes = install(menu=not args.desktop_only,
                        desktop=not args.menu_only)
    except RuntimeError as exc:
        print("Не получилось: %s" % exc, file=sys.stderr)
        return 1

    print("Готово.")
    for line in notes:
        print("  " + line)
    if args.desktop_only or not args.menu_only:
        print()
        print("Если на ярлыке значок «нет доверия» — правый клик → "
              "«Разрешить запуск».")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
