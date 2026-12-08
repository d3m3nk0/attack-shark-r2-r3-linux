# -*- coding: utf-8 -*-
"""r2prefs — запоминает тему, язык и мелочи между запусками.

Файл один и маленький: ~/.config/r2gui/settings.json на Linux,
%APPDATA%\\r2gui\\settings.json на Windows. Ошибки чтения/записи не ломают
программу: настройки просто остаются по умолчанию.

Ключ shortcut: "" — ярлыки ещё не создавались, "auto" — созданы при первом
запуске, "off" — пользователь их убрал и больше не навязываем.
"""

import json
import os
import sys
import tempfile

APP_DIR = "r2gui"
FILE = "settings.json"
DEFAULTS = {"theme": "dark", "lang": "ru", "shortcut": ""}
CHOICES = {"theme": ("dark", "light"), "lang": ("ru", "en"),
           "shortcut": ("", "auto", "off")}


def config_path():
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(
            os.path.expanduser("~"), ".config")
    return os.path.join(base, APP_DIR, FILE)


def load():
    values = dict(DEFAULTS)
    try:
        with open(config_path(), encoding="utf-8") as fh:
            saved = json.load(fh)
    except (OSError, ValueError):
        return values
    if not isinstance(saved, dict):
        return values
    for key, allowed in CHOICES.items():
        if saved.get(key) in allowed:
            values[key] = saved[key]
    return values


def save(theme, lang, **changes):
    """Записать тему и язык, не теряя остальные ключи."""
    values = load()
    values["theme"] = theme if theme in CHOICES["theme"] else values["theme"]
    values["lang"] = lang if lang in CHOICES["lang"] else values["lang"]
    for key, value in changes.items():
        if key not in DEFAULTS or value in CHOICES.get(key, (value,)):
            values[key] = value

    path = config_path()
    folder = os.path.dirname(path)
    try:
        os.makedirs(folder, exist_ok=True)
        handle, temp = tempfile.mkstemp(prefix="settings-", dir=folder)
        with os.fdopen(handle, "w", encoding="utf-8") as fh:
            json.dump(values, fh, indent=2)
        os.replace(temp, path)
        return True
    except OSError:
        return False
