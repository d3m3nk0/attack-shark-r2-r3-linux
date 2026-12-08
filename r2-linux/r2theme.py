# -*- coding: utf-8 -*-
"""r2theme — две темы оформления и большой кот для окна.

Тёмная тема — родная для фирменной программы ATTACK SHARK: почти чёрный фон,
красный акцент. Светлая — та же геометрия и тот же красный, но на белом.
Кот-маскот собирается отдельно (см. _tools/make_mascot.py) из настоящей
картинки кота и уже впечатан в цвет поверхности: на тёмной шерсть подсвечена
и вокруг силуэта мягкое свечение, на светлой кот чёрный, как в оригинале.
"""

import os
import sys
import tkinter as tk
from tkinter import ttk

HERE = os.path.dirname(os.path.abspath(__file__))
ICON_DIR = os.path.join(HERE, "icons")
WINDOWS = sys.platform.startswith("win")


class Palette:
    """Набор цветов темы. Обычный объект: P.BG, P.CARD и т. д."""

    def __init__(self, name, **colors):
        self.name = name
        self.__dict__.update(colors)


DARK = Palette(
    "dark",
    BG="#0e1014", PANEL="#151820", CARD="#1b1f28", FIELD="#11141a",
    LINE="#272d3a", TEXT="#e9ecf1", MUTED="#8b94a5", DIM="#5f6878",
    ACCENT="#e2402f", ACCENT_HI="#f05a48", OK="#3ecf8e", WARN="#f0b429",
    DEMO="#5b8def", BANNER="#2b1520", SEL="#20242e",
    BTN="#232936", BTN_HI="#2c3444", BTN_OFF="#181c24", BTN_DIS_FG="#5d6675",
    GHOST_HI="#1b1f28", TRACK="#2b323f", KNOB="#ffffff", ON_ACCENT="#ffffff",
    CAT="white",
)

LIGHT = Palette(
    "light",
    BG="#f2f4f9", PANEL="#ffffff", CARD="#ffffff", FIELD="#f6f8fc",
    LINE="#e1e6ef", TEXT="#161b26", MUTED="#5f6b7d", DIM="#8a94a3",
    ACCENT="#d63c2a", ACCENT_HI="#ec5340", OK="#12835f", WARN="#a86a00",
    DEMO="#3a68c8", BANNER="#fdecea", SEL="#eef2f9",
    BTN="#e9edf5", BTN_HI="#dfe5f0", BTN_OFF="#cfd6e2", BTN_DIS_FG="#9aa4b3",
    GHOST_HI="#e8ecf4", TRACK="#ccd4e0", KNOB="#ffffff", ON_ACCENT="#ffffff",
    CAT="black",
)

THEMES = {"dark": DARK, "light": LIGHT}


def palette(name):
    return THEMES.get(name, DARK)


def ui_font(size=10, bold=False):
    family = "Segoe UI" if WINDOWS else "DejaVu Sans"
    return (family, size, "bold") if bold else (family, size)


def mono_font(size=10):
    return ("Consolas", size) if WINDOWS else ("DejaVu Sans Mono", size)


def apply_style(root, p):
    """Настроить ttk под выбранную тему. Вызывается до сборки окон."""
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    root.configure(bg=p.BG)
    style.configure(
        ".", background=p.BG, foreground=p.TEXT, fieldbackground=p.FIELD,
        bordercolor=p.LINE, lightcolor=p.LINE, darkcolor=p.LINE,
        focuscolor=p.ACCENT, font=ui_font(10),
    )
    style.configure("TFrame", background=p.BG)
    style.configure("Panel.TFrame", background=p.PANEL)
    style.configure("Card.TFrame", background=p.CARD)
    style.configure("TLabel", background=p.BG, foreground=p.TEXT)
    style.configure("Muted.TLabel", background=p.BG, foreground=p.MUTED)
    style.configure("Card.TLabel", background=p.CARD, foreground=p.TEXT)
    style.configure("CardMuted.TLabel", background=p.CARD, foreground=p.MUTED)
    style.configure("Title.TLabel", background=p.BG, foreground=p.TEXT,
                    font=ui_font(15, True))
    style.configure("Sub.TLabel", background=p.BG, foreground=p.MUTED,
                    font=ui_font(9))
    style.configure("CardTitle.TLabel", background=p.CARD, foreground=p.TEXT,
                    font=ui_font(9, True))

    style.configure("TButton", background=p.BTN, foreground=p.TEXT,
                    borderwidth=0, relief="flat", lightcolor=p.BTN,
                    darkcolor=p.BTN, bordercolor=p.BTN,
                    padding=(12, 7), font=ui_font(9))
    style.map("TButton",
              background=[("active", p.BTN_HI), ("disabled", p.BTN_OFF)],
              foreground=[("disabled", p.BTN_DIS_FG)])
    style.configure("Accent.TButton", background=p.ACCENT, foreground=p.ON_ACCENT,
                    borderwidth=0, relief="flat", lightcolor=p.ACCENT,
                    darkcolor=p.ACCENT, bordercolor=p.ACCENT,
                    padding=(16, 8), font=ui_font(9, True))
    style.map("Accent.TButton",
              background=[("active", p.ACCENT_HI), ("disabled", p.BTN_OFF)],
              foreground=[("disabled", p.BTN_DIS_FG)])
    style.configure("Ghost.TButton", background=p.BG, foreground=p.MUTED,
                    borderwidth=0, relief="flat", lightcolor=p.BG,
                    darkcolor=p.BG, bordercolor=p.BG,
                    padding=(10, 6), font=ui_font(9))
    style.map("Ghost.TButton", background=[("active", p.GHOST_HI)],
              foreground=[("active", p.TEXT)])

    style.configure("TEntry", fieldbackground=p.FIELD, foreground=p.TEXT,
                    insertcolor=p.TEXT, bordercolor=p.LINE, padding=4)
    style.configure("Card.TEntry", fieldbackground=p.FIELD, foreground=p.TEXT,
                    insertcolor=p.TEXT, bordercolor=p.LINE, padding=4)

    style.configure("TCombobox", fieldbackground=p.FIELD, background=p.BTN,
                    foreground=p.TEXT, arrowcolor=p.TEXT, padding=4,
                    selectbackground=p.FIELD, selectforeground=p.TEXT)
    style.map("TCombobox",
              fieldbackground=[("readonly", p.FIELD)],
              foreground=[("readonly", p.TEXT)],
              selectbackground=[("readonly", p.FIELD)],
              selectforeground=[("readonly", p.TEXT)])
    root.option_add("*TCombobox*Listbox.background", p.CARD)
    root.option_add("*TCombobox*Listbox.foreground", p.TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", p.ACCENT)
    root.option_add("*TCombobox*Listbox.selectForeground", p.ON_ACCENT)
    root.option_add("*TCombobox*Listbox.font", ui_font(9))

    for name in ("TRadiobutton", "TCheckbutton",
                 "Card.TRadiobutton", "Card.TCheckbutton"):
        style.configure(name, background=p.CARD, foreground=p.TEXT,
                        font=ui_font(9))
        style.map(name, background=[("active", p.CARD)],
                  indicatorcolor=[("selected", p.ACCENT),
                                  ("!selected", p.FIELD)])

    style.configure("Card.Horizontal.TScale", background=p.CARD,
                    troughcolor=p.FIELD, bordercolor=p.LINE,
                    lightcolor=p.ACCENT, darkcolor=p.ACCENT)
    style.map("Card.Horizontal.TScale", background=[("active", p.CARD)])


_MASCOTS = {}


def mascot(theme, height=420, surface="bg"):
    """Большой кот под тему и под поверхность окна (bg или panel).

    PNG уже «впечатан» в цвет поверхности: Tk на Windows не смешивает альфу
    с фоном виджета, иначе вокруг кота был бы светлый прямоугольник.
    """
    key = (theme, surface, height)
    if key in _MASCOTS:
        return _MASCOTS[key]
    for size in (height, 420, 300, 560, 180):
        path = os.path.join(ICON_DIR, "r2mascot-%s-%s-%d.png"
                            % (theme, surface, size))
        if not os.path.exists(path):
            continue
        try:
            image = tk.PhotoImage(file=path)
        except (tk.TclError, RuntimeError):
            return None
        _MASCOTS[key] = image
        return image
    return None
