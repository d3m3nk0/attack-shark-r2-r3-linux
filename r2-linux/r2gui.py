#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""r2gui — графический конфигуратор ATTACK SHARK R2/R3 (семейство PAN1080).

Работает на Linux (hidraw) и на Windows (hid.dll) — транспорт выбирается по
платформе. Все записи идут кадрами, собранными так же, как в штатном
драйвере, и всегда проверяются чтением обратно.

Есть две темы (тёмная и светлая), переключатель языка RU/EN и большая
домашняя страница: кот-маскот, модель мыши и найденная клавиатура.

Запуск:
    python3 r2gui.py                     # с мышью
    python3 r2gui.py --demo              # без мыши, на записанном образце
    python3 r2gui.py --theme light       # светлая тема
    python3 r2gui.py --lang en           # английский интерфейс
"""

import base64
import json
import os
import queue
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
from tkinter import filedialog, ttk

# ------------------------------------------------------------------ транспорт

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import r2ctl  # noqa: E402
import r2devices  # noqa: E402
import r2i18n  # noqa: E402
import r2prefs  # noqa: E402
import r2shortcut  # noqa: E402
import r2theme  # noqa: E402
from r2theme import apply_style, mascot, mono_font, ui_font  # noqa: E402

WINDOWS = sys.platform.startswith("win")
if WINDOWS:
    import hidwin as _win  # noqa: E402

tr = r2i18n.tr
trf = r2i18n.trf

# Текущая палитра. Меняется до сборки окна, поэтому все виджеты берут P.*
# уже из нужной темы; при переключении темы окно собирается заново.
P = r2theme.DARK


def use_theme(name):
    global P
    P = r2theme.palette(name)
    return P


def find_config_devices():
    """Устройства с интерфейсом конфигурации (usage FFFF:0002)."""
    if WINDOWS:
        return _win.find_mice()
    return r2ctl.find_mice(r2ctl.scan())


class NoAccess(RuntimeError):
    """Мышь на месте, но hidraw закрыт: нужен udev-правило (один раз)."""

    def __init__(self, message, paths):
        super().__init__(message)
        self.paths = paths        # [(путь, "3151:402D", причина), ...]


def _blocked_nodes():
    nodes = []
    for u in getattr(r2ctl, "UNREADABLE", []):
        if u.get("vid") != r2ctl.VID_ATTACK_SHARK:
            continue
        pid = u.get("pid")
        nodes.append((
            u["path"],
            "%04X:%04X" % (u["vid"], pid) if pid is not None else "?",
            u.get("error") or tr("нет доступа"),
        ))
    return nodes


def open_first():
    mice = find_config_devices()
    if not mice:
        blocked = _blocked_nodes()
        if blocked:
            raise NoAccess(tr("нет доступа к узлу hidraw"), blocked)
        raise RuntimeError(tr(
            "Мышь не найдена.\n\n"
            "Проверьте, что R2/R3 подключена, и выполните\n"
            "    python3 r2ctl.py detect"))
    try:
        return mice[0].open()
    except PermissionError:
        raise NoAccess(trf("нет доступа к {path}", path=mice[0].path),
                       [(mice[0].path, "", tr("нет доступа"))])


# ------------------------------------------------------------------ демо-режим


class DemoDev:
    """Устройство-заглушка: отдаёт блоки, записанные с настоящей мыши."""

    path = "демо /dev/hidraw4"
    vid = 0x3151
    pid = 0x402D

    def __init__(self, model_id=1893):
        self.model_id = model_id
        self.blocks = demo_blocks(model_id)

    def read_block(self, cmd, tries=1, expect_echo=True):
        block = self.blocks.get(cmd)
        if block is None:
            return None
        time.sleep(0.05)
        return bytearray(block)

    def write_frame(self, frame):
        time.sleep(0.05)
        return True


def _demo_option0():
    block = bytearray(r2ctl.REPORT_LEN)
    block[r2ctl.OFF_PROFILE] = 0
    block[r2ctl.OFF_POLLING] = r2ctl.POLLING_CODES[1000]
    block[r2ctl.OFF_DEBOUNCE] = 7
    block[r2ctl.OFF_FLAGS] = 0
    block[24:32] = bytes([3, 3, 4, 7, 255, 0, 0, 0])   # свет: тип 3, скорость 3,
    #                                                    яркость 4, красный
    block[40:48] = bytes([60, 0, 5, 0, 90, 0, 5, 0])      # сон BT 60 с / 5 мин,
    #                                                    2.4G 90 с / 5 мин
    block[r2ctl.OFF_XSENS] = 100
    block[r2ctl.OFF_YSENS] = 100
    block[r2ctl.OFF_LIFT] = 0
    block[r2ctl.OFF_ANGLE] = 0
    block[0] = r2ctl.CMD_GET_OPTION0
    block[7] = (0xFF - (sum(block[0:7]) & 0xFF)) & 0xFF
    return bytes(block)


def _demo_option1(model_id=1893):
    if model_id == 1643:                     # R3: заводская таблица из шести
        values = [800, 1200, 2000, 3300, 3500, 9900]
    else:                                    # R2: как записано с живой мыши
        values = [3150, 0, 0, 0, 0, 0]
    slots = [{"x": value, "y": value, "rgb_num": 0} for value in values]
    return r2ctl.option1_command(0, 4 if model_id == 1643 else 0, slots)


def _demo_buttons():
    block = bytearray(r2ctl.REPORT_LEN)
    block[0] = r2ctl.CMD_GET_KEYMATRIX
    rows = [
        (0, "01 00 f0 00"), (1, "01 00 f1 00"), (2, "01 00 f2 00"),
        (3, "01 00 f4 00"), (4, "01 00 f3 00"), (5, "14 00 00 00"),
        (6, "0a 05 00 00"), (12, "01 00 f9 01"), (13, "01 00 f9 ff"),
        (14, "01 00 f5 01"), (15, "01 00 f5 ff"),
    ]
    for index, raw in rows:
        block[4 * index:4 * index + 4] = bytes.fromhex(raw)
    return bytes(block)


def _demo_rev():
    block = bytearray(r2ctl.REPORT_LEN)
    block[0] = r2ctl.CMD_GET_REV
    block[0:8] = bytes.fromhex("80 00 03 00 00 00 00 7f")
    return bytes(block)


def _demo_infor(model_id=1893):
    block = bytearray(r2ctl.REPORT_LEN)
    header = bytearray.fromhex("8f 00 00 00 00 05 00 70")
    header[1:5] = struct.pack("<I", model_id)
    block[0:8] = header
    return bytes(block)


def demo_blocks(model_id=1893):
    return {
        r2ctl.CMD_GET_OPTION0: _demo_option0(),
        r2ctl.CMD_GET_OPTION1: _demo_option1(model_id),
        r2ctl.CMD_GET_KEYMATRIX: _demo_buttons(),
        r2ctl.CMD_GET_REV: _demo_rev(),
        r2ctl.CMD_GET_INFOR: _demo_infor(model_id),
    }


# ------------------------------------------------------------------ оформление

POLLING_VALUES = [8000, 4000, 2000, 1000, 500, 250, 125]
LIFT_MM = {0: "0.7", 1: "1.0", 2: "2.0"}

F_POLLING = r2ctl.OFF_POLLING
F_DEBOUNCE = r2ctl.OFF_DEBOUNCE
F_LIFT = r2ctl.OFF_LIFT
F_ANGLE = r2ctl.OFF_ANGLE
F_XSENS = r2ctl.OFF_XSENS
F_YSENS = r2ctl.OFF_YSENS

LIGHT_PRESETS = [
    ("красный", "#ff0000"),
    ("белый", "#ffffff"),
    ("синий", "#1e6bff"),
    ("зелёный", "#22c55e"),
    ("бирюза", "#22d3ee"),
    ("фиолет", "#a855f7"),
]

ICON_DIR = r2theme.ICON_DIR


def icon_image(size=64):
    """Иконка приложения (чёрный кот) как PhotoImage; None, если файлов нет."""
    for name in ("r2cat-%d.png" % size, "r2cat.png"):
        path = os.path.join(ICON_DIR, name)
        if not os.path.exists(path):
            continue
        try:
            return tk.PhotoImage(file=path)
        except (tk.TclError, RuntimeError):
            return None
    return None


def apply_icon(window):
    """Поставить кота вместо стандартной пиктограммы Tk (и в панели задач)."""
    image = icon_image(64)
    if image is not None:
        for default in (True, False):
            try:
                window.iconphoto(default, image)
            except tk.TclError:
                pass
        # Tk не держит ссылку сам — без неё картинку съест сборщик мусора.
        window._icon_image = image
    ico = os.path.join(ICON_DIR, "r2cat.ico")
    if WINDOWS and os.path.exists(ico):
        # На Windows заголовок и панель задач берут именно .ico, и именно
        # у этого окна: default= отвечает только за следующие окна.
        for setter in (lambda: window.iconbitmap(bitmap=ico),
                       lambda: window.iconbitmap(default=ico)):
            try:
                setter()
            except tk.TclError:
                pass


class Card(tk.Frame):
    """Карточка: заголовок, подпись и тело для элементов."""

    def __init__(self, parent, title, subtitle=None):
        super().__init__(parent, bg=P.CARD, highlightbackground=P.LINE,
                         highlightthickness=1)
        head = tk.Frame(self, bg=P.CARD)
        head.pack(fill="x", padx=14, pady=(12, 0))
        tk.Label(head, text=title, bg=P.CARD, fg=P.TEXT,
                 font=ui_font(9, True)).pack(side="left")
        if subtitle:
            tk.Label(head, text=subtitle, bg=P.CARD, fg=P.MUTED,
                     font=ui_font(8)).pack(side="right")
        self.body = tk.Frame(self, bg=P.CARD)
        self.body.pack(fill="both", expand=True, padx=14, pady=(10, 14))


class Slider(tk.Canvas):
    """Ползунок, нарисованный вручную: тонкая дорожка и круглая ручка."""

    def __init__(self, parent, variable, from_=0, to=100):
        super().__init__(parent, bg=P.CARD, highlightthickness=0, bd=0,
                         height=22, cursor="hand2")
        self.var = variable
        self.lo, self.hi = float(from_), float(to)
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Button-1>", self._move)
        self.bind("<B1-Motion>", self._move)
        variable.trace_add("write", lambda *_a: self._draw())

    def _value(self):
        try:
            return float(self.var.get())
        except (tk.TclError, ValueError):
            return self.lo

    def _draw(self):
        width = self.winfo_width()
        if width < 30:
            return
        height = self.winfo_height()
        middle = height / 2.0
        pad = 8
        self.delete("all")
        self.create_line(pad, middle, width - pad, middle,
                         fill=P.FIELD, width=4, capstyle="round")
        span = self.hi - self.lo or 1.0
        ratio = min(max((self._value() - self.lo) / span, 0.0), 1.0)
        x = pad + ratio * (width - 2 * pad)
        self.create_line(pad, middle, x, middle, fill=P.ACCENT,
                         width=4, capstyle="round")
        self.create_oval(x - 7, middle - 7, x + 7, middle + 7,
                         fill=P.ACCENT, outline=P.ACCENT)

    def _move(self, event):
        width = self.winfo_width()
        if width < 30:
            return
        span = self.hi - self.lo or 1.0
        ratio = min(max((event.x - 8) / float(width - 16), 0.0), 1.0)
        self.var.set(int(round(self.lo + ratio * span)))


class Toggle(tk.Frame):
    """Переключатель в виде тумблера: заметнее галочки в тёмной теме."""

    def __init__(self, parent, variable, text):
        super().__init__(parent, bg=P.CARD)
        self.var = variable
        self.canvas = tk.Canvas(self, width=38, height=22, bg=P.CARD,
                                highlightthickness=0, bd=0, cursor="hand2")
        self.canvas.pack(side="left")
        self.label = tk.Label(self, text=text, bg=P.CARD, fg=P.TEXT,
                              font=ui_font(9), cursor="hand2")
        self.label.pack(side="left", padx=(8, 0))
        for widget in (self.canvas, self.label):
            widget.bind("<Button-1>", self._toggle)
        variable.trace_add("write", lambda *_a: self._draw())
        self._draw()

    def _toggle(self, _event):
        self.var.set(not bool(self.var.get()))

    def _draw(self):
        on = bool(self.var.get())
        self.canvas.delete("all")
        track = P.ACCENT if on else P.TRACK
        self.canvas.create_oval(3, 4, 17, 18, fill=track, outline=track)
        self.canvas.create_oval(21, 4, 35, 18, fill=track, outline=track)
        self.canvas.create_rectangle(10, 4, 28, 18, fill=track, outline=track)
        knob = 31 if on else 7
        self.canvas.create_oval(knob - 6, 5, knob + 6, 17,
                                fill=P.KNOB, outline="")


class App(tk.Tk):
    def __init__(self, demo=False, theme=None, lang=None, demo_keyboard=False,
                 page="home", demo_model=None, demo_banner=False):
        # className — это WM_CLASS окна: по нему панель задач и меню находят
        # ярлык и ставят кота вместо стандартной иконки Tk.
        super().__init__(className="R2gui")
        prefs = r2prefs.load()
        self.prefs = prefs
        self.theme_name = theme or prefs["theme"]
        r2i18n.set_lang(lang or prefs["lang"])
        use_theme(self.theme_name)
        self.demo_model = 1643 if str(demo_model).lower() in ("r3", "1643") \
            else 1893
        self.demo_banner = demo_banner

        self.demo = demo
        self.demo_keyboard = demo_keyboard or demo
        self.title(tr("ATTACK SHARK — настройка") + (tr(" (демо)") if demo else ""))
        self.minsize(1000, 700)
        self.geometry("1040x780+60+60" if demo else "1040x780")
        apply_style(self, P)
        apply_icon(self)

        self.dev = None
        self.opt0 = None
        self.opt1 = None
        self.buttons = None
        self.firmware = None
        self.model = None
        self.busy = False
        self.dpi_vars = []
        self.nav_items = {}
        self.pages = {}
        self.current = page if page in ("home", "settings", "dpi",
                                        "buttons", "info") else "home"
        self.keyboards = []
        self.shortcut_label = None

        self._build()
        r2i18n.translate_tree(self)
        self.after(120, self.refresh)
        if os.environ.get("R2I18N_CHECK"):
            self.after(1600, self._check_i18n)

    # ---------------------------------------------------------------- разметка
    def _build(self):
        self._build_header()
        body = tk.Frame(self, bg=P.BG)
        body.pack(fill="both", expand=True)
        self._build_sidebar(body)

        wrap = tk.Frame(body, bg=P.BG)
        wrap.pack(side="left", fill="both", expand=True)
        self._build_banner(wrap)
        self.content = tk.Frame(wrap, bg=P.BG)
        self.content.pack(fill="both", expand=True, padx=(18, 18), pady=(14, 10))

        for key, builder in (("home", self._page_home),
                             ("settings", self._page_settings),
                             ("dpi", self._page_dpi),
                             ("buttons", self._page_buttons),
                             ("info", self._page_info)):
            page = tk.Frame(self.content, bg=P.BG)
            page.grid(row=0, column=0, sticky="nsew")
            self.pages[key] = page
            builder(page)
        self.content.rowconfigure(0, weight=1)
        self.content.columnconfigure(0, weight=1)

        self._build_footer()
        self._select(self.current)

    def _rebuild(self):
        """Пересобрать окно: смена темы или языка. Настройки перечитываются."""
        if self.busy:
            return
        for child in self.winfo_children():
            child.destroy()
        self.nav_items = {}
        self.pages = {}
        self.dpi_vars = []
        self.shortcut_label = None
        self._build()
        r2i18n.translate_tree(self)
        self.after(60, self.refresh)

    def toggle_theme(self):
        self.set_theme("light" if self.theme_name == "dark" else "dark")

    def set_theme(self, name):
        if name not in r2theme.THEMES or name == self.theme_name:
            return
        self.theme_name = name
        use_theme(name)
        apply_style(self, P)
        r2prefs.save(self.theme_name, r2i18n.lang())
        self._rebuild()

    def set_language(self, code):
        r2i18n.set_lang(code)
        r2prefs.save(self.theme_name, r2i18n.lang())
        self._rebuild()

    def _chip(self, parent, text, command, active=False, pad=9):
        label = tk.Label(parent, text=text,
                         bg=P.ACCENT if active else P.BTN,
                         fg=P.ON_ACCENT if active else P.MUTED,
                         font=ui_font(9, active), padx=pad, pady=4,
                         cursor="hand2")
        label.bind("<Button-1>", lambda _e: command())
        label.bind("<Enter>", lambda _e: label.configure(
            fg=P.ON_ACCENT if active else P.TEXT))
        label.bind("<Leave>", lambda _e: label.configure(
            fg=P.ON_ACCENT if active else P.MUTED))
        return label

    def _build_header(self):
        head = tk.Frame(self, bg=P.PANEL, height=76)
        head.pack(fill="x")
        head.pack_propagate(False)

        logo = tk.Frame(head, bg=P.ACCENT, width=42, height=42)
        logo.pack(side="left", padx=(18, 12), pady=17)
        logo.pack_propagate(False)
        self.logo_text = tk.Label(logo, text="R2", bg=P.ACCENT, fg=P.ON_ACCENT,
                                  font=ui_font(13, True))
        self.logo_text.pack(expand=True)

        titles = tk.Frame(head, bg=P.PANEL)
        titles.pack(side="left", pady=16)
        tk.Label(titles, text="ATTACK SHARK", bg=P.PANEL, fg=P.TEXT,
                 font=ui_font(13, True)).pack(anchor="w")
        self.info_var = tk.StringVar(value=tr("поиск мыши…"))
        tk.Label(titles, textvariable=self.info_var, bg=P.PANEL, fg=P.MUTED,
                 font=ui_font(9)).pack(anchor="w")

        right = tk.Frame(head, bg=P.PANEL)
        right.pack(side="right", padx=18)

        if self.demo:
            self.demo_chip = tk.Label(right, text=tr("ДЕМО"), bg=P.DEMO,
                                      fg=P.ON_ACCENT, font=ui_font(8, True),
                                      padx=8, pady=3)
            self.demo_chip.pack(side="left", padx=(0, 12))

        lang_box = tk.Frame(right, bg=P.PANEL)
        lang_box.pack(side="left", padx=(0, 14))
        for code in ("ru", "en"):
            chip = self._chip(lang_box, code.upper(),
                              lambda c=code: self.set_language(c),
                              active=r2i18n.lang() == code)
            chip.pack(side="left", padx=(0, 4))

        theme_box = tk.Frame(right, bg=P.PANEL)
        theme_box.pack(side="left", padx=(0, 12))
        for name, icon in (("light", "☀"), ("dark", "☾")):
            chip = self._chip(theme_box, icon,
                              lambda n=name: self.set_theme(n),
                              active=self.theme_name == name, pad=8)
            chip.configure(font=ui_font(11))
            chip.pack(side="left", padx=(0, 4))

        ttk.Button(right, text=tr("Обновить"), style="TButton",
                   command=self.refresh).pack(side="left", padx=(8, 0))

    def _build_banner(self, parent):
        """Полоса предупреждения над страницами (появляется по нужде)."""
        self.banner = tk.Frame(parent, bg=P.BANNER)
        tk.Frame(self.banner, bg=P.ACCENT, width=3).pack(side="left", fill="y")
        box = tk.Frame(self.banner, bg=P.BANNER)
        box.pack(side="left", fill="x", expand=True, padx=(12, 8), pady=10)
        self.banner_title = tk.Label(box, bg=P.BANNER, fg=P.TEXT, anchor="w",
                                     font=ui_font(10, True))
        self.banner_title.pack(fill="x")
        self.banner_text = tk.Label(box, bg=P.BANNER, fg=P.MUTED, anchor="w",
                                    justify="left", wraplength=520,
                                    font=ui_font(9))
        self.banner_text.pack(fill="x", pady=(3, 0))
        self.banner_actions = tk.Frame(self.banner, bg=P.BANNER)
        self.banner_actions.pack(side="right", padx=(0, 12))

    def _show_banner(self, title, text, actions=()):
        self.banner_title.configure(text=title)
        self.banner_text.configure(text=text)
        for widget in self.banner_actions.winfo_children():
            widget.destroy()
        for label, command, style in actions:
            ttk.Button(self.banner_actions, text=label, style=style,
                       command=command).pack(side="left", padx=(4, 0))
        if not self.banner.winfo_manager():
            self.banner.pack(fill="x", padx=18, pady=(12, 0), before=self.content)

    def _hide_banner(self):
        if self.banner.winfo_manager():
            self.banner.pack_forget()

    def _grant_access(self):
        """Установить udev-правило: pkexec спросит пароль, sudo не нужен."""
        script = os.path.join(HERE, "grant.sh")
        rules = os.path.join(HERE, "90-attackshark-r2.rules")
        if not os.path.exists(script) or not os.path.exists(rules):
            self._dialog(
                tr("Нет grant.sh"),
                tr("Рядом с r2gui.py нет grant.sh и файла правил.\n"
                   "Установите всё вручную: sudo bash install.sh"))
            return
        pkexec = shutil.which("pkexec")
        if not pkexec:
            self._dialog(
                tr("Нужны права root"),
                trf("В системе нет pkexec. Выполните в терминале:\n\n"
                    "    sudo bash {path}\n\n"
                    "и переподключите приёмник.", path=script))
            return

        # Запускать нельзя прямо с шары: root может не видеть gvfs/cifs-монтирование,
        # поэтому оба файла сначала копируются в /tmp.
        stage = tempfile.mkdtemp(prefix="r2-grant-")
        for name in ("grant.sh", "90-attackshark-r2.rules"):
            shutil.copy2(os.path.join(HERE, name), os.path.join(stage, name))
        staged = os.path.join(stage, "grant.sh")
        self._status(tr("Запрашиваю права через pkexec…"), P.WARN)

        def work():
            try:
                proc = subprocess.run([pkexec, "bash", staged],
                                      capture_output=True, text=True)
                return proc.returncode, (proc.stdout or "") + (proc.stderr or "")
            finally:
                shutil.rmtree(stage, ignore_errors=True)

        self._run(work, self._granted)

    def _granted(self, result):
        code, output = result
        if code == 0:
            self._status(tr("Правило установлено — проверяю мышь…"), P.OK)
            self._hide_banner()
            self.after(400, self.refresh)
            return
        tail = [line for line in (output or "").strip().splitlines() if line.strip()]
        self._status(tr("Правило не установлено"), P.ACCENT)
        self._dialog(tr("Правило не установлено"),
                     "\n".join(tail[-4:]) or "pkexec: %d" % code)

    def _dialog(self, title, text):
        """Окно в стиле приложения вместо системного messagebox."""
        win = tk.Toplevel(self)
        win.title("ATTACK SHARK")
        win.configure(bg=P.PANEL)
        win.resizable(False, False)
        win.transient(self)
        apply_icon(win)

        inner = tk.Frame(win, bg=P.PANEL)
        inner.pack(fill="both", expand=True, padx=20, pady=18)
        tk.Label(inner, text=title, bg=P.PANEL, fg=P.TEXT, anchor="w",
                 font=ui_font(11, True)).pack(fill="x")
        tk.Label(inner, text=text, bg=P.PANEL, fg=P.MUTED, anchor="w",
                 justify="left", wraplength=430,
                 font=ui_font(9)).pack(fill="x", pady=(8, 0))

        buttons = tk.Frame(inner, bg=P.PANEL)
        buttons.pack(fill="x", pady=(16, 0))
        ttk.Button(buttons, text=tr("Понятно"), style="Accent.TButton",
                   command=win.destroy).pack(side="right")

        win.bind("<Escape>", lambda _e: win.destroy())
        win.update_idletasks()
        x = self.winfo_rootx() + (self.winfo_width() - win.winfo_width()) // 2
        y = self.winfo_rooty() + (self.winfo_height() - win.winfo_height()) // 3
        win.geometry("+%d+%d" % (max(x, 0), max(y, 0)))
        win.grab_set()
        win.focus_set()

    def _build_sidebar(self, parent):
        side = tk.Frame(parent, bg=P.PANEL, width=196)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)

        tk.Label(side, text=tr("УСТРОЙСТВО"), bg=P.PANEL, fg=P.DIM,
                 font=ui_font(8, True)).pack(anchor="w", padx=18, pady=(18, 8))

        for key, label in (("home", "Главная"),
                           ("settings", "Настройки"),
                           ("dpi", "DPI и сенсор"),
                           ("buttons", "Кнопки"),
                           ("info", "О мыши")):
            item = tk.Frame(side, bg=P.PANEL, height=40)
            item.pack(fill="x")
            item.pack_propagate(False)
            bar = tk.Frame(item, bg=P.PANEL, width=3)
            bar.pack(side="left", fill="y")
            text = tk.Label(item, text=label, bg=P.PANEL, fg=P.MUTED,
                            font=ui_font(10), anchor="w", padx=15)
            text.pack(side="left", fill="both", expand=True)
            for widget in (item, text):
                widget.bind("<Button-1>", lambda _e, k=key: self._select(k))
                widget.bind("<Enter>", lambda _e, t=text, i=item: (
                    t.configure(fg=P.TEXT), i.configure(bg=P.SEL)))
                widget.bind("<Leave>", lambda _e, i=item, t=text, k=key: (
                    i.configure(bg=P.SEL if k == self.current else P.PANEL),
                    t.configure(fg=P.TEXT if k == self.current else P.MUTED)))
            self.nav_items[key] = (item, bar, text)

        foot = tk.Frame(side, bg=P.PANEL)
        foot.pack(side="bottom", fill="x", padx=16, pady=(0, 14))
        self.side_dot = tk.Label(foot, text="●", bg=P.PANEL, fg=P.DIM,
                                 font=ui_font(8))
        self.side_dot.pack(side="left")
        self.side_status = tk.Label(foot, text=tr("нет мыши"), bg=P.PANEL,
                                    fg=P.DIM, font=ui_font(8), anchor="w")
        self.side_status.pack(side="left", padx=(6, 0))

        self.side_cat = tk.Label(side, bg=P.PANEL, bd=0)
        cat = mascot(self.theme_name, 180, surface="panel")
        if cat is not None:
            self.side_cat.configure(image=cat)
            self.side_cat.image = cat
            self.side_cat.pack(side="bottom", pady=(0, 6))

    def _build_footer(self):
        foot = tk.Frame(self, bg=P.PANEL, height=34)
        foot.pack(fill="x", side="bottom")
        foot.pack_propagate(False)
        self.dot = tk.Label(foot, text="●", bg=P.PANEL, fg=P.MUTED,
                            font=ui_font(10))
        self.dot.pack(side="left", padx=(18, 8))
        self.status_var = tk.StringVar(value=tr("Готово"))
        tk.Label(foot, textvariable=self.status_var, bg=P.PANEL, fg=P.MUTED,
                 font=ui_font(9), anchor="w").pack(side="left")
        self.path_var = tk.StringVar(value="")
        tk.Label(foot, textvariable=self.path_var, bg=P.PANEL, fg=P.DIM,
                 font=mono_font(8), anchor="e").pack(side="right", padx=18)
        tk.Label(foot, text="d3m3n · DeepSeek Harness", bg=P.PANEL, fg=P.DIM,
                 font=ui_font(8)).pack(side="right", padx=(0, 4))

    def _select(self, key):
        if key not in self.pages:
            return
        self.current = key
        self.pages[key].tkraise()
        for name, (item, bar, text) in self.nav_items.items():
            active = name == key
            item.configure(bg=P.SEL if active else P.PANEL)
            text.configure(bg=P.SEL if active else P.PANEL,
                           fg=P.TEXT if active else P.MUTED)
            bar.configure(bg=P.ACCENT if active else P.PANEL)

    # ------------------------------------------------------------- страница: главная
    def _page_home(self, page):
        wrap = tk.Frame(page, bg=P.BG)
        wrap.pack(fill="both", expand=True)
        wrap.columnconfigure(0, weight=1)
        wrap.columnconfigure(1, weight=0)
        wrap.rowconfigure(0, weight=1)

        left = tk.Frame(wrap, bg=P.BG)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 18))

        tk.Label(left, text="Всё под контролем", bg=P.BG, fg=P.TEXT,
                 font=ui_font(18, True), anchor="w").pack(fill="x")
        tk.Label(left, text=(
            "Настройки читаются прямо с приёмника, без фирменного драйвера. "
            "Переключите тему или язык в шапке — кот подстроится под фон."),
            bg=P.BG, fg=P.MUTED, anchor="w", justify="left", wraplength=455,
            font=ui_font(9)).pack(fill="x", pady=(6, 18))

        mouse_card = Card(left, "МЫШЬ", "определена автоматически")
        mouse_card.pack(fill="x", pady=(0, 12))
        self.home_mouse_title = tk.Label(
            mouse_card.body, text="—", bg=P.CARD, fg=P.TEXT, anchor="w",
            font=ui_font(15, True))
        self.home_mouse_title.pack(fill="x")
        self.home_mouse_sub = tk.Label(
            mouse_card.body, text="", bg=P.CARD, fg=P.MUTED, anchor="w",
            justify="left", wraplength=470, font=ui_font(9))
        self.home_mouse_sub.pack(fill="x", pady=(2, 0))

        kbd_card = Card(left, "КЛАВИАТУРА", "определена автоматически")
        kbd_card.pack(fill="x")
        self.home_kbd_title = tk.Label(
            kbd_card.body, text="—", bg=P.CARD, fg=P.TEXT, anchor="w",
            font=ui_font(13, True))
        self.home_kbd_title.pack(fill="x")
        self.home_kbd_sub = tk.Label(
            kbd_card.body, text="", bg=P.CARD, fg=P.MUTED, anchor="w",
            justify="left", wraplength=470, font=ui_font(9))
        self.home_kbd_sub.pack(fill="x", pady=(2, 0))

        actions = tk.Frame(left, bg=P.BG)
        actions.pack(fill="x", pady=(16, 0))
        ttk.Button(actions, text=tr("Открыть настройки"), style="Accent.TButton",
                   command=lambda: self._select("settings")).pack(side="left")
        ttk.Button(actions, text=tr("Открыть DPI"), style="Ghost.TButton",
                   command=lambda: self._select("dpi")).pack(side="left", padx=6)
        ttk.Button(actions, text=tr("Копия"), style="Ghost.TButton",
                   command=self.save_backup).pack(side="left")
        ttk.Button(actions, text=tr("Восстановить"), style="Ghost.TButton",
                   command=self.restore_backup).pack(side="left", padx=6)

        right = tk.Frame(wrap, bg=P.BG, width=360)
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_propagate(False)
        cat = mascot(self.theme_name, 420)
        if cat is not None:
            holder = tk.Frame(right, bg=P.BG)
            holder.pack(fill="both", expand=True)
            image = tk.Label(holder, image=cat, bg=P.BG, bd=0)
            image.image = cat
            image.pack(expand=True)
            tk.Label(holder, text="ATTACK SHARK · PAN1080", bg=P.BG, fg=P.DIM,
                     font=ui_font(8)).pack(pady=(0, 2))
            tk.Label(holder,
                     text="d3m3n  ·  DeepSeek Harness  ·  DeepSeek-V4.1-Flash",
                     bg=P.BG, fg=P.DIM, font=ui_font(8)).pack(pady=(0, 6))

    # ------------------------------------------------------------- страница: настройки
    def _page_settings(self, page):
        actions = tk.Frame(page, bg=P.BG)
        actions.pack(side="bottom", fill="x", pady=(12, 0))
        ttk.Button(actions, text=tr("Записать настройки"), style="Accent.TButton",
                   command=self.apply_settings).pack(side="right")

        grid = tk.Frame(page, bg=P.BG)
        grid.pack(fill="both", expand=True)
        grid.columnconfigure(0, weight=1, uniform="col")
        grid.columnconfigure(1, weight=1, uniform="col")

        # --- частота опроса и кнопки -------------------------------------
        poll = Card(grid, "ОПРОС И КЛИК", "частота, антидребезг")
        poll.grid(row=0, column=0, sticky="nsew", padx=(0, 8), pady=(0, 8))
        poll.body.columnconfigure(1, weight=1)

        tk.Label(poll.body, text="Частота опроса", bg=P.CARD, fg=P.TEXT,
                 font=ui_font(9)).grid(row=0, column=0, sticky="w", pady=6)
        self.polling_var = tk.StringVar(value="—")
        box = ttk.Combobox(poll.body, textvariable=self.polling_var, width=12,
                           state="readonly",
                           values=[trf("{v} Гц", v=v) for v in POLLING_VALUES])
        box.grid(row=0, column=1, sticky="e", pady=6)

        tk.Label(poll.body, text="Антидребезг", bg=P.CARD, fg=P.TEXT,
                 font=ui_font(9)).grid(row=1, column=0, sticky="w", pady=(12, 0))
        self.debounce_var = tk.IntVar(value=0)
        self.debounce_lbl = tk.Label(poll.body, text=trf("{v} мс", v=0),
                                     bg=P.CARD, fg=P.ACCENT,
                                     font=ui_font(9, True))
        self.debounce_lbl.grid(row=1, column=1, sticky="e")
        deb = Slider(poll.body, self.debounce_var, 0, 20)
        deb.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        self.debounce_var.trace_add(
            "write", lambda *_a: self.debounce_lbl.configure(
                text=trf("{v} мс", v=self.debounce_var.get())))

        self.angle_var = tk.BooleanVar()
        Toggle(poll.body, self.angle_var,
               "Прямая коррекция (angle snap)").grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(14, 2))
        self.smooth_var = tk.BooleanVar()
        Toggle(poll.body, self.smooth_var,
               "Сглаживание (motion sync)").grid(
            row=4, column=0, columnspan=2, sticky="w", pady=2)

        # --- сенсор -------------------------------------------------------
        self.sensor_card = Card(grid, "СЕНСОР", "PAW3950")
        sens = self.sensor_card
        sens.grid(row=0, column=1, sticky="nsew", padx=(8, 0), pady=(0, 8))
        sens.body.columnconfigure(1, weight=1)

        tk.Label(sens.body, text="Высота отрыва", bg=P.CARD, fg=P.TEXT,
                 font=ui_font(9)).grid(row=0, column=0, sticky="w", pady=(0, 4))
        lift = tk.Frame(sens.body, bg=P.CARD)
        lift.grid(row=0, column=1, sticky="e")
        self.lift_var = tk.IntVar(value=0)
        self.lod_radios = []
        for code in (0, 1, 2):
            radio = ttk.Radiobutton(
                lift, text=trf("{v} мм", v=LIFT_MM[code]), value=code,
                variable=self.lift_var, style="Card.TRadiobutton")
            radio.pack(side="left", padx=(6, 0))
            self.lod_radios.append(radio)

        tk.Label(sens.body, text="Чувствительность X", bg=P.CARD, fg=P.TEXT,
                 font=ui_font(9)).grid(row=1, column=0, sticky="w", pady=(14, 0))
        self.xsens_lbl = tk.Label(sens.body, text="100", bg=P.CARD, fg=P.ACCENT,
                                  font=ui_font(9, True))
        self.xsens_lbl.grid(row=1, column=1, sticky="e")
        self.xsens_var = tk.IntVar(value=100)
        Slider(sens.body, self.xsens_var, 1, 255).grid(
            row=2, column=0, columnspan=2, sticky="ew", pady=(4, 8))
        self.xsens_var.trace_add(
            "write", lambda *_a: self.xsens_lbl.configure(
                text=str(self.xsens_var.get())))

        tk.Label(sens.body, text="Чувствительность Y", bg=P.CARD, fg=P.TEXT,
                 font=ui_font(9)).grid(row=3, column=0, sticky="w")
        self.ysens_lbl = tk.Label(sens.body, text="100", bg=P.CARD, fg=P.ACCENT,
                                  font=ui_font(9, True))
        self.ysens_lbl.grid(row=3, column=1, sticky="e")
        self.ysens_var = tk.IntVar(value=100)
        Slider(sens.body, self.ysens_var, 1, 255).grid(
            row=4, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        self.ysens_var.trace_add(
            "write", lambda *_a: self.ysens_lbl.configure(
                text=str(self.ysens_var.get())))

        # --- подсветка ----------------------------------------------------
        light = Card(grid, "ПОДСВЕТКА", "экспериментально")
        light.grid(row=1, column=0, sticky="nsew", padx=(0, 8), pady=(8, 0))
        light.body.columnconfigure(1, weight=1)
        light.body.columnconfigure(3, weight=1)

        self.light_var = tk.BooleanVar()
        Toggle(light.body, self.light_var, "Подсветка включена").grid(
            row=0, column=0, columnspan=2, sticky="w")

        tk.Label(light.body, text="Тип", bg=P.CARD, fg=P.TEXT,
                 font=ui_font(9)).grid(row=1, column=0, sticky="w", pady=(8, 0))
        self.light_type_var = tk.StringVar(value="3")
        ttk.Combobox(light.body, textvariable=self.light_type_var, width=6,
                     state="readonly",
                     values=[str(i) for i in range(0, 9)]).grid(
            row=1, column=1, sticky="w", pady=(8, 0), padx=(8, 0))

        tk.Label(light.body, text="Яркость", bg=P.CARD, fg=P.TEXT,
                 font=ui_font(9)).grid(row=1, column=2, sticky="e")
        self.light_bright_lbl = tk.Label(light.body, text="4", bg=P.CARD,
                                         fg=P.ACCENT, font=ui_font(9, True))
        self.light_bright_lbl.grid(row=1, column=3, sticky="e")
        self.light_bright_var = tk.IntVar(value=4)
        Slider(light.body, self.light_bright_var, 0, 7).grid(
            row=2, column=0, columnspan=4, sticky="ew", pady=(2, 8))
        self.light_bright_var.trace_add(
            "write", lambda *_a: self.light_bright_lbl.configure(
                text=str(self.light_bright_var.get())))

        tk.Label(light.body, text="Скорость", bg=P.CARD, fg=P.TEXT,
                 font=ui_font(9)).grid(row=3, column=0, sticky="w")
        self.light_speed_lbl = tk.Label(light.body, text="3", bg=P.CARD,
                                        fg=P.ACCENT, font=ui_font(9, True))
        self.light_speed_lbl.grid(row=3, column=1, sticky="w", padx=(8, 0))
        self.light_speed_var = tk.IntVar(value=3)
        Slider(light.body, self.light_speed_var, 0, 7).grid(
            row=4, column=0, columnspan=4, sticky="ew", pady=(2, 8))
        self.light_speed_var.trace_add(
            "write", lambda *_a: self.light_speed_lbl.configure(
                text=str(self.light_speed_var.get())))

        tk.Label(light.body, text="Цвет", bg=P.CARD, fg=P.TEXT,
                 font=ui_font(9)).grid(row=5, column=0, sticky="w")
        colors = tk.Frame(light.body, bg=P.CARD)
        colors.grid(row=5, column=1, columnspan=3, sticky="w", padx=(8, 0))
        self.light_rgb_var = tk.StringVar(value="#ff0000")
        self.swatch = tk.Label(colors, text="", bg="#ff0000", width=3, height=1,
                               highlightbackground=P.LINE, highlightthickness=1)
        self.swatch.pack(side="left")
        ttk.Entry(colors, textvariable=self.light_rgb_var, width=9,
                  style="Card.TEntry").pack(side="left", padx=8)
        self.light_rgb_var.trace_add(
            "write", lambda *_a: self._sync_swatch())
        for name, hexv in LIGHT_PRESETS:
            b = tk.Label(colors, text="", bg=hexv, width=2, height=1,
                         highlightbackground=P.LINE, highlightthickness=1,
                         cursor="hand2")
            b.pack(side="left", padx=2)
            b.bind("<Button-1>", lambda _e, h=hexv: self.light_rgb_var.set(h))

        # --- сон, питание и прочее (только чтение) --------------------------
        power = Card(grid, "СОН И ПРОЧЕЕ", "только чтение")
        power.grid(row=1, column=1, sticky="nsew", padx=(8, 0), pady=(8, 0))
        power.body.columnconfigure(1, weight=1)

        def read_row(row, label, value="—", accent=False, muted=False):
            tk.Label(power.body, text=label, bg=P.CARD,
                     fg=P.MUTED if muted else P.TEXT,
                     font=ui_font(9)).grid(row=row, column=0, sticky="w",
                                           pady=(0, 5))
            var = tk.StringVar(value=value)
            tk.Label(power.body, textvariable=var, bg=P.CARD,
                     fg=P.ACCENT if accent else P.TEXT,
                     font=ui_font(9, accent)).grid(row=row, column=1,
                                                   sticky="e", pady=(0, 5))
            return var

        self.sleep_vars = {
            "w24": read_row(0, "2.4 ГГц", accent=True),
            "bt": read_row(1, "Bluetooth", accent=True),
        }
        self.power_var = read_row(2, "Питание")
        self.extra_vars = {
            "profile": read_row(3, "Профиль", muted=True),
            "led_select": read_row(4, "LED select", muted=True),
            "power_save": read_row(5, "Энергосбережение", muted=True),
            "sensor_fps": read_row(6, "Сенсор 8K", muted=True),
            "wheel_to_button": read_row(7, "Колесо → кнопка", muted=True),
            "button_to_wheel": read_row(8, "Кнопка → колесо", muted=True),
        }
        tk.Label(power.body, text="с — до сна, мин — глубокий сон",
                 bg=P.CARD, fg=P.MUTED, font=ui_font(8), anchor="w",
                 justify="left").grid(row=9, column=0, columnspan=2,
                                      sticky="w", pady=(6, 0))

    def _sync_swatch(self):
        value = self.light_rgb_var.get().strip()
        if len(value) == 7 and value.startswith("#"):
            try:
                int(value[1:], 16)
            except ValueError:
                return
            self.swatch.configure(bg=value)

    # ------------------------------------------------------------- страница: DPI
    def _page_dpi(self, page):
        head = tk.Frame(page, bg=P.BG)
        head.pack(fill="x")
        tk.Label(head, text="Шесть ступеней чувствительности",
                 bg=P.BG, fg=P.TEXT, font=ui_font(11, True)).pack(side="left")
        self.dpi_note = tk.Label(head, text="", bg=P.BG, fg=P.MUTED,
                                 font=ui_font(9))
        self.dpi_note.pack(side="right")

        card = Card(page, "ТАБЛИЦА DPI", "слоты 1–6")
        card.pack(fill="both", expand=True, pady=(10, 0))
        body = card.body
        body.columnconfigure(7, weight=1, minsize=110)

        for col, text in ((2, "X"), (4, "Y"), (6, "Цвет LED"), (7, "уровень")):
            tk.Label(body, text=text, bg=P.CARD, fg=P.DIM,
                     font=ui_font(8, True)).grid(row=0, column=col, sticky="w",
                                                 padx=6, pady=(0, 6))

        self.active_var = tk.IntVar(value=0)
        self.dpi_vars = []
        self.dpi_bars = []
        for i in range(6):
            ttk.Radiobutton(body, value=i, variable=self.active_var,
                            style="Card.TRadiobutton").grid(
                row=1 + i, column=0, sticky="w", padx=(6, 0), pady=5)

            tk.Label(body, text=f"{i + 1}", bg=P.CARD, fg=P.MUTED, width=2,
                     font=ui_font(9)).grid(row=1 + i, column=1, sticky="w")

            x_var = tk.StringVar()
            y_var = tk.StringVar()
            rgb_var = tk.StringVar()
            ttk.Entry(body, textvariable=x_var, width=7,
                      style="Card.TEntry").grid(row=1 + i, column=2, sticky="w",
                                                padx=6, pady=5)
            tk.Label(body, text="×", bg=P.CARD, fg=P.MUTED,
                     font=ui_font(8)).grid(row=1 + i, column=3)
            ttk.Entry(body, textvariable=y_var, width=7,
                      style="Card.TEntry").grid(row=1 + i, column=4, sticky="w",
                                                padx=6, pady=5)

            swatch = tk.Label(body, text="", bg=P.FIELD, width=2, height=1,
                              highlightbackground=P.LINE, highlightthickness=1)
            swatch.grid(row=1 + i, column=5, sticky="w", padx=(6, 2))
            ttk.Entry(body, textvariable=rgb_var, width=9,
                      style="Card.TEntry").grid(row=1 + i, column=6, sticky="w",
                                                padx=(2, 6), pady=5)
            rgb_var.trace_add("write", lambda *_a, w=swatch, v=rgb_var:
                              _paint_swatch(w, v.get()))

            bar = tk.Frame(body, bg=P.FIELD, height=6)
            bar.grid(row=1 + i, column=7, sticky="ew", padx=(6, 8))
            fill = tk.Frame(bar, bg=P.ACCENT, height=6, width=0)
            fill.pack(side="left", fill="y")
            self.dpi_bars.append(fill)
            x_var.trace_add("write", lambda *_a, idx=i: self._paint_dpi_bar(idx))
            bar.bind("<Configure>", lambda _e, idx=i: self._paint_dpi_bar(idx))

            self.dpi_vars.append((x_var, y_var, rgb_var))

        presets = tk.Frame(page, bg=P.BG)
        presets.pack(fill="x", pady=(12, 0))
        tk.Label(presets, text="Быстро:", bg=P.BG, fg=P.MUTED,
                 font=ui_font(9)).pack(side="left", padx=(0, 6))
        for value in (400, 800, 1600, 3200, 6400, 12800):
            ttk.Button(presets, text=str(value), style="Ghost.TButton",
                       command=lambda v=value: self._dpi_preset(v)).pack(
                side="left", padx=2)
        ttk.Button(presets, text=tr("Записать DPI"), style="Accent.TButton",
                   command=self.apply_dpi).pack(side="right")
        self.after(250, lambda: [self._paint_dpi_bar(i) for i in range(6)])

    def _paint_dpi_bar(self, index):
        try:
            value = int(self.dpi_vars[index][0].get() or 0)
        except (ValueError, IndexError):
            return
        bar = self.dpi_bars[index]
        parent = bar.master
        width = max(parent.winfo_width(), 1)
        limit = (self.model or {}).get("dpi_max", 42000)
        ratio = min(max(value / float(limit), 0.0), 1.0)
        bar.configure(width=int(width * ratio) if value > 0 else 0)

    def _dpi_preset(self, value):
        try:
            index = int(self.active_var.get())
        except (ValueError, tk.TclError):
            index = 0
        x_var, y_var, _rgb = self.dpi_vars[index]
        x_var.set(str(value))
        y_var.set(str(value))

    # ------------------------------------------------------------- страница: кнопки
    def _page_buttons(self, page):
        card = Card(page, "МАТРИЦА КНОПОК", "как отдаёт мышь")
        card.pack(fill="both", expand=True)
        self.buttons_text = tk.Text(
            card.body, height=14, relief="flat", bd=0, bg=P.FIELD, fg=P.TEXT,
            insertbackground=P.TEXT, font=mono_font(10), padx=12, pady=10,
            highlightthickness=1, highlightbackground=P.LINE)
        self.buttons_text.pack(fill="both", expand=True)

    # ------------------------------------------------------------- страница: инфо
    def _page_info(self, page):
        actions = tk.Frame(page, bg=P.BG)
        actions.pack(side="bottom", fill="x", pady=(12, 0))

        linux = sys.platform.startswith("linux")
        remove = ttk.Button(actions, text=tr("Убрать ярлыки"),
                            style="Ghost.TButton", command=self.remove_shortcut)
        remove.pack(side="right")
        make = ttk.Button(actions, text=tr("Ярлык в меню и на столе"),
                          style="Ghost.TButton", command=self.make_shortcut)
        make.pack(side="right", padx=(0, 6))
        if not linux:
            for button in (remove, make):
                button.state(["disabled"])

        self.shortcut_label = tk.Label(
            actions, text="", bg=P.BG, fg=P.MUTED, font=ui_font(8),
            anchor="w", justify="left", wraplength=430)
        self.shortcut_label.pack(side="left", fill="x", expand=True)
        self._refresh_shortcut_label()

        card = Card(page, "СОСТОЯНИЕ", "прочитано с устройства")
        card.pack(fill="both", expand=True)
        self.summary = tk.Text(
            card.body, relief="flat", bd=0, bg=P.FIELD, fg=P.TEXT,
            insertbackground=P.TEXT, font=mono_font(10), padx=12, pady=10,
            highlightthickness=1, highlightbackground=P.LINE)
        self.summary.pack(fill="both", expand=True)

    # ------------------------------------------------------------------ ярлыки
    def _refresh_shortcut_label(self):
        """Подпись около кнопок: что уже стоит в меню и на рабочем столе."""
        if self.shortcut_label is None:
            return
        try:
            state = r2shortcut.status()
        except Exception:                     # noqa: BLE001 — подпись не главное
            self.shortcut_label.configure(text="", fg=P.DIM)
            return
        if not sys.platform.startswith("linux"):
            text, color = tr("ярлыки .desktop — только в Linux"), P.DIM
        elif state["menu"] and state["desktop"]:
            text, color = (tr("ярлыки: меню и рабочий стол · {where}").format(
                where=state["desktop_dir"]), P.MUTED)
        elif state.get("system") and not state.get("menu_local", True):
            text, color = tr("ярлык: меню системный (install.sh)"), P.MUTED
        elif state["menu"]:
            text, color = tr("ярлык: только меню"), P.MUTED
        elif state["desktop"]:
            text, color = tr("ярлык: только рабочий стол"), P.MUTED
        else:
            text, color = tr("ярлыков нет — создаются кнопкой справа"), P.DIM
        self.shortcut_label.configure(text=text, fg=color)

    def make_shortcut(self):
        try:
            notes = r2shortcut.install()
        except Exception as exc:              # noqa: BLE001 — показать причину
            self._dialog(tr("Не получилось"), str(exc))
            return
        r2prefs.save(self.theme_name, r2i18n.lang(), shortcut="auto")
        self.prefs["shortcut"] = "auto"
        self._refresh_shortcut_label()
        self._status(tr("Ярлык создан: меню и рабочий стол"), P.OK)
        self._dialog(tr("Ярлык готов"), "\n".join(notes))

    def remove_shortcut(self):
        try:
            gone = r2shortcut.remove()
        except Exception as exc:              # noqa: BLE001
            self._dialog(tr("Не получилось"), str(exc))
            return
        r2prefs.save(self.theme_name, r2i18n.lang(), shortcut="off")
        self.prefs["shortcut"] = "off"
        self._refresh_shortcut_label()
        self._status(trf("Убрано ярлыков: {n}", n=len(gone)), P.MUTED)

    def auto_shortcut(self):
        """Первый запуск из папки: ярлыки появляются сами, один раз.

        Если пользователь их убрал (shortcut=off) — больше не навязываем.
        """
        if self.prefs.get("shortcut"):
            return
        notes = r2shortcut.auto_install()
        if not notes:
            return
        r2prefs.save(self.theme_name, r2i18n.lang(), shortcut="auto")
        self.prefs["shortcut"] = "auto"
        self._refresh_shortcut_label()
        self._status(tr("Ярлык добавлен в меню и на рабочий стол"), P.OK)

    # ------------------------------------------------------------ обмен с мышью
    def _run(self, work, on_done):
        if self.busy:
            return
        self.busy = True
        self._status(tr("Обмен с устройством…"), P.WARN)

        # Результат возвращаем через очередь: Tk нельзя трогать из чужого
        # потока, а ждать его — обычным after() в главном.
        results = queue.Queue()

        def runner():
            try:
                results.put(("ok", work()))
            except Exception as exc:          # noqa: BLE001 — показать пользователю
                results.put(("err", exc))

        threading.Thread(target=runner, daemon=True).start()
        self._collect(results, on_done)

    def _collect(self, results, on_done):
        try:
            kind, value = results.get_nowait()
        except queue.Empty:
            self.after(40, lambda: self._collect(results, on_done))
            return
        self.busy = False
        if kind == "err":
            self._failed(value)
            return
        try:
            on_done(value)
        except Exception as exc:              # noqa: BLE001
            self._failed(exc)

    def _failed(self, exc):
        self.busy = False
        # Клавиатуру видно и без мыши: обновляем карточки главной страницы.
        if not self.keyboards:
            self.keyboards = [r2devices.demo_keyboard()] if self.demo_keyboard \
                else r2devices.keyboards()
        self._show_home(None)
        if isinstance(exc, NoAccess):
            self._show_no_access(exc)
            return
        self._status(trf("Ошибка: {err}", err=exc), P.ACCENT)
        self._dialog(tr("Не получилось"), str(exc))

    def _show_no_access(self, exc):
        nodes = exc.paths or [("hidraw", "", tr("нет доступа"))]
        path, ids, reason = nodes[0]
        where = "%s (%s)" % (path, ids) if ids else path
        extra = ""
        if reason and reason != tr("нет доступа"):
            extra = " (%s)" % reason
        detail = trf("Узел {path} закрыт без root{reason}.", path=where,
                     reason=extra)
        if len(nodes) > 1:
            detail += " " + trf("Тот же приёмник виден ещё в {n} узлах.",
                                n=len(nodes) - 1)
        detail += " " + tr("Правило ставится один раз — пароль спросит pkexec.")
        self._show_banner(
            tr("Мышь подключена, но нет доступа к hidraw"),
            detail,
            ((tr("Дать доступ"), self._grant_access, "Accent.TButton"),
             (tr("Обновить"), self.refresh, "TButton")),
        )
        self._status(tr("нет доступа к hidraw — нужно udev-правило"), P.ACCENT)
        self.side_status.configure(text=tr("нет доступа"))
        self.side_dot.configure(fg=P.ACCENT)

    def _status(self, text, color=None):
        self.status_var.set(text)
        self.dot.configure(fg=color or P.MUTED)

    def _require_device(self):
        if self.dev is None:
            raise RuntimeError(tr("Сначала подключите мышь и нажмите «Обновить»."))
        return self.dev

    # ---------------------------------------------------------------- чтение
    def refresh(self):
        def work():
            self.dev = DemoDev(self.demo_model) if self.demo else open_first()
            keyboards = [r2devices.demo_keyboard()] if self.demo_keyboard \
                else r2devices.keyboards()
            return (
                self.dev.read_block(r2ctl.CMD_GET_OPTION0, tries=4),
                self.dev.read_block(r2ctl.CMD_GET_OPTION1, tries=4),
                self.dev.read_block(r2ctl.CMD_GET_KEYMATRIX, expect_echo=False),
                self.dev.read_block(r2ctl.CMD_GET_REV),
                self.dev.read_block(r2ctl.CMD_GET_INFOR),
                keyboards,
            )

        self._run(work, self._show_all)

    def _show_all(self, payload):
        self._hide_banner()
        opt0, opt1, buttons, rev, infor, keyboards = payload
        model_id = None
        if infor:
            model_id = struct.unpack("<I", bytes(infor[1:5]))[0]
        model = r2ctl.model_info(model_id) if model_id else None
        self.model = model
        self.keyboards = keyboards

        if opt0 is None:
            raise RuntimeError(tr("Мышь не ответила на чтение настроек."))

        self.opt0 = opt0
        self.opt1 = opt1
        self.buttons = buttons
        self.firmware = None
        if rev:
            self.firmware = f"{(rev[2] << 8) | rev[1]:#06x}"

        settings = r2ctl.decode_option0(opt0)
        polling = settings["polling_hz"]
        self.polling_var.set(trf("{v} Гц", v=polling)
                             if isinstance(polling, int) else "—")
        sleep = settings["sleep"]
        for key, sec, deep in (("w24", sleep["w24_s"], sleep["w24_deep_s"]),
                               ("bt", sleep["bt_s"], sleep["bt_deep_s"])):
            self.sleep_vars[key].set(trf("{s} с / {m} мин", s=sec, m=deep))
        self.power_var.set(tr("зарядка") if settings["charging"]
                           else tr("от батареи"))
        self.extra_vars["profile"].set(str(settings["profile"]))
        for key in ("led_select", "power_save", "sensor_fps"):
            self.extra_vars[key].set(tr("да") if settings[key] else tr("нет"))
        self.extra_vars["wheel_to_button"].set(str(settings["wheel_to_button"]))
        self.extra_vars["button_to_wheel"].set(str(settings["button_to_wheel"]))
        self.debounce_var.set(settings["debounce_ms"])
        self.debounce_lbl.configure(
            text=trf("{v} мс", v=settings["debounce_ms"]))
        steps = model["lod_mm"] if model else [0.7, 1.0, 2.0]
        for i, radio in enumerate(self.lod_radios):
            if i < len(steps):
                radio.configure(text=trf("{v} мм", v="%g" % steps[i]),
                                state="normal")
            else:
                radio.configure(text="—", state="disabled")
        self.lift_var.set(opt0[F_LIFT] if opt0[F_LIFT] < len(steps) else 0)
        self.angle_var.set(settings["angle_snap"])
        self.smooth_var.set(settings["motion_sync"])
        self.light_var.set(settings["light_on"])
        light = settings["light"]
        self.light_type_var.set(str(light["type"]))
        self.light_bright_var.set(light["brightness"])
        self.light_bright_lbl.configure(text=str(light["brightness"]))
        self.light_speed_var.set(light["speed"])
        self.light_speed_lbl.configure(text=str(light["speed"]))
        rgb = light["rgb"]
        self.light_rgb_var.set("#%02x%02x%02x" % (rgb[0], rgb[1], rgb[2]))
        self.xsens_var.set(settings["x_sensitivity"])
        self.xsens_lbl.configure(text=str(settings["x_sensitivity"]))
        self.ysens_var.set(settings["y_sensitivity"])
        self.ysens_lbl.configure(text=str(settings["y_sensitivity"]))

        header = trf("{pid}  ·  прошивка {fw}",
                     pid="%04X" % self.dev.pid,
                     fw=self.firmware or "—")
        if model:
            header += "  ·  %s / %s" % (model["name"], model["sensor"])
            self.logo_text.configure(text=model["name"])
        if self.demo:
            header = tr("демо-режим") + "  ·  " + header
        self.info_var.set(header)
        path = str(self.dev.path)
        if len(path) > 64:
            path = "…" + path[-58:]
        self.path_var.set("dev: " + path)
        self.side_status.configure(
            text=(model["name"] + " / " + model["sensor"]) if model else "R2/R3")
        self.side_dot.configure(fg=P.OK)
        self._show_home(model)

        if opt1 is not None:
            dpi = r2ctl.decode_option1(opt1)
            self.active_var.set(dpi["active_slot"])
            empty = 0
            for i, (x_var, y_var, rgb_var) in enumerate(self.dpi_vars):
                if i < len(dpi["slots"]):
                    slot = dpi["slots"][i]
                    x_var.set(str(slot["x"]))
                    y_var.set(str(slot["y"]))
                    rgb_var.set(slot["rgb"])
                    if slot["x"] == 0:
                        empty += 1
                    self._paint_dpi_bar(i)
            self.dpi_note.configure(
                text=tr("слоты 2–6 пусты (0)") if empty == 5
                else trf("заполнено слотов: {n}", n=6 - empty))

        lines = [
            (tr("профиль"), settings["profile"]),
            (tr("частота опроса"), trf("{v} Гц", v=settings["polling_hz"])),
            (tr("антидребезг"), trf("{v} мс", v=settings["debounce_ms"])),
            (tr("высота отрыва"), self._lift_text(opt0[F_LIFT])),
            (tr("чувствительность X/Y"),
             f"{settings['x_sensitivity']} / {settings['y_sensitivity']}"),
            (tr("тип подсветки"), light["type"]),
            (tr("яркость / скорость"),
             f"{light['brightness']} / {light['speed']}"),
            (tr("цвет"), "#%02x%02x%02x" % (rgb[0], rgb[1], rgb[2])),
            (tr("сон 2.4G"), trf("{v} с", v=settings["sleep"]["w24_s"])),
            (tr("глубокий сон"), trf("{v} с", v=settings["sleep"]["w24_deep_s"])),
            (tr("энергосбережение"), settings["power_save"]),
            (tr("зарядка (состояние)"), settings["charging"]),
        ]
        self.summary.configure(state="normal")
        self.summary.delete("1.0", "end")
        self.summary.insert("1.0", "\n".join(
            "%-22s%s" % (name, value) for name, value in lines))
        self.summary.configure(state="disabled")

        self._show_buttons(buttons)
        self._status(tr("Настройки прочитаны"), P.OK)
        if self.demo_banner:
            self._show_no_access(NoAccess(
                tr("нет доступа к узлу hidraw"),
                [("/dev/hidraw4", "%04X:%04X" % (self.dev.vid, self.dev.pid),
                  tr("нет доступа"))]))

    def _show_home(self, model):
        if model:
            self.home_mouse_title.configure(text=model["name"])
            sub = "%s  ·  %04X:%04X  ·  %s %s" % (
                model["sensor"], self.dev.vid, self.dev.pid,
                tr("прошивка"), self.firmware or "—")
        else:
            self.home_mouse_title.configure(text="R2 / R3")
            sub = tr("не найдена — подключите приёмник")
        self.home_mouse_sub.configure(text=sub)

        kbd = r2devices.primary_keyboard(self.keyboards)
        if kbd:
            name = kbd["name"]
            if kbd["name"].lower().endswith(" keyboard"):
                name = kbd["name"][:-len(" keyboard")]
            self.home_kbd_title.configure(text=name)
            detail = tr("подключена")
            if kbd.get("vid") is not None:
                detail += "  ·  %04X:%04X" % (kbd["vid"], kbd["pid"])
            self.home_kbd_sub.configure(text=detail)
        else:
            self.home_kbd_title.configure(text="—")
            self.home_kbd_sub.configure(text=tr("не найдена — подключите клавиатуру"))

    def _show_buttons(self, block):
        self.buttons_text.configure(state="normal")
        self.buttons_text.delete("1.0", "end")
        if block is None:
            self.buttons_text.insert("1.0", tr("матрица кнопок недоступна"))
        else:
            self.buttons_text.insert(
                "1.0", tr("КНОПКА        ИНДЕКС   КОД") + "\n" + "─" * 34 + "\n")
            for entry in r2ctl.decode_buttons(block):
                name = entry["name"]
                if name.startswith("кнопка "):
                    name = trf("кнопка {n}", n=name.split()[1])
                else:
                    name = tr(name)
                self.buttons_text.insert(
                    "end", "%-14s%3d      %s\n" % (name, entry["index"],
                                                   entry["raw"]))
        self.buttons_text.configure(state="disabled")

    # ---------------------------------------------------------------- запись
    def _no_write_in_demo(self):
        if self.demo:
            self._status(tr("Демо-режим: запись отключена, запустите без --demo"),
                         P.WARN)
            return True
        return False

    def apply_settings(self):
        if self._no_write_in_demo():
            return
        dev = self.dev
        if dev is None:
            self._status(tr("Сначала нажмите «Обновить»"))
            return
        base = self.opt0

        def work():
            new = bytearray(base)
            label = self.polling_var.get().strip()
            try:
                hz = int(label.split()[0])
            except (ValueError, IndexError):
                hz = None
            if hz in r2ctl.POLLING_CODES:
                new[F_POLLING] = r2ctl.POLLING_CODES[hz]
            new[F_DEBOUNCE] = max(0, min(20, int(self.debounce_var.get())))
            new[F_LIFT] = int(self.lift_var.get())
            new[F_ANGLE] = 1 if self.angle_var.get() else 0
            new[F_XSENS] = max(1, min(255, int(self.xsens_var.get())))
            new[F_YSENS] = max(1, min(255, int(self.ysens_var.get())))

            # свет: хранится в блоке 0xD3 на смещении 24
            new[r2ctl.OFF_LIGHT + 0] = max(0, min(255, int(self.light_type_var.get() or 0)))
            new[r2ctl.OFF_LIGHT + 2] = max(0, min(7, int(self.light_bright_var.get())))
            new[r2ctl.OFF_LIGHT + 1] = max(0, min(7, int(self.light_speed_var.get())))
            rgb = self.light_rgb_var.get().strip().lstrip("#")
            if len(rgb) == 6:
                try:
                    value = int(rgb, 16)
                except ValueError:
                    value = None
                if value is not None:
                    new[r2ctl.OFF_LIGHT + 4] = (value >> 16) & 0xFF
                    new[r2ctl.OFF_LIGHT + 5] = (value >> 8) & 0xFF
                    new[r2ctl.OFF_LIGHT + 6] = value & 0xFF

            flags = new[r2ctl.OFF_FLAGS] | (new[r2ctl.OFF_FLAGS + 1] << 8)
            flags = flags | r2ctl.FLAG_SMOOTH if self.smooth_var.get() \
                else flags & ~r2ctl.FLAG_SMOOTH
            flags = flags | r2ctl.FLAG_LIGHT_ON if self.light_var.get() \
                else flags & ~r2ctl.FLAG_LIGHT_ON
            new[r2ctl.OFF_FLAGS] = flags & 0xFF
            new[r2ctl.OFF_FLAGS + 1] = (flags >> 8) & 0xFF

            frame = r2ctl.option0_command(new)
            if not dev.write_frame(frame):
                raise RuntimeError(tr("Приёмник не дал отправить кадр настроек."))
            return dev.read_block(r2ctl.CMD_GET_OPTION0, tries=4)

        def done(check):
            if check is None:
                self._status(tr("Записано, но прочитать обратно не удалось"), P.WARN)
                return
            got = r2ctl.decode_option0(check)
            self.opt0 = check
            self._status(trf(
                "Записано: опрос {hz} Гц, антидребезг {ms} мс, отрыв {lift}",
                hz=got["polling_hz"], ms=got["debounce_ms"],
                lift=self._lift_text(check[F_LIFT])), P.OK)
            self.refresh()

        self._run(work, done)

    def apply_dpi(self):
        if self._no_write_in_demo():
            return
        dev = self.dev
        if dev is None or self.opt1 is None:
            self._status(tr("Сначала нажмите «Обновить»"))
            return
        base = self.opt1

        def work():
            slots = []
            for i, (x_var, y_var, rgb_var) in enumerate(self.dpi_vars):
                try:
                    x = int(x_var.get() or 0)
                    y = int(y_var.get() or 0)
                except ValueError:
                    raise RuntimeError(trf("Ступень {n}: нужны числа в X и Y.",
                                           n=i + 1))
                try:
                    rgb_num = int(rgb_var.get().lstrip("#") or "0", 16)
                except ValueError:
                    rgb_num = 0
                slots.append({"x": x, "y": y, "rgb_num": rgb_num})
            frame = r2ctl.option1_command(base[1], int(self.active_var.get()), slots)
            if not dev.write_frame(frame):
                raise RuntimeError(tr("Приёмник не дал отправить таблицу DPI."))
            return dev.read_block(r2ctl.CMD_GET_OPTION1, tries=4)

        def done(check):
            if check is None:
                self._status(tr("Записано, но прочитать обратно не удалось"), P.WARN)
                return
            self.opt1 = check
            dpi = r2ctl.decode_option1(check)
            active = dpi["slots"][dpi["active_slot"]]["x"] if dpi["slots"] else "?"
            self._status(trf("DPI записаны. Активная ступень: {dpi}", dpi=active),
                         P.OK)
            self.refresh()

        self._run(work, done)

    # ---------------------------------------------------------------- копии
    def _lift_text(self, index):
        """Подпись высоты отрыва по модели: у R3 ступеней всего две."""
        steps = self.model["lod_mm"] if self.model else [0.7, 1.0, 2.0]
        return trf("{v} мм", v="%g" % steps[index]) if index < len(steps) else "—"

    def save_backup(self):
        if self.opt0 is None:
            self._status(tr("Сначала нажмите «Обновить»"))
            return
        path = filedialog.asksaveasfilename(
            title=tr("Сохранить резервную копию"),
            defaultextension=".json",
            initialfile="attackshark-r2-backup.json",
            filetypes=[("JSON", "*.json")],
        )
        if not path:
            return
        payload = {
            "created": time.strftime("%Y-%m-%d %H:%M:%S"),
            "device": {
                "vid": "%04X" % self.dev.vid,
                "pid": "%04X" % self.dev.pid,
                "firmware": self.firmware,
            },
            "blocks": {
                "option0": base64.b64encode(self.opt0).decode(),
                "option1": base64.b64encode(self.opt1 or b"").decode(),
                "buttons": base64.b64encode(self.buttons or b"").decode(),
            },
        }
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=False)
        self._status(trf("Копия сохранена: {name}", name=os.path.basename(path)),
                     P.OK)
        self._show_home(self.model)

    def restore_backup(self):
        """Применить сохранённую копию: блок настроек и таблицу DPI."""
        if self._no_write_in_demo():
            return
        dev = self.dev
        if dev is None:
            self._status(tr("Сначала нажмите «Обновить»"))
            return
        path = filedialog.askopenfilename(
            title=tr("Открыть резервную копию"),
            filetypes=[("JSON", "*.json")],
        )
        if not path:
            return
        with open(path, encoding="utf-8") as fh:
            payload = json.load(fh)
        blocks = {k: base64.b64decode(v) for k, v in payload.get("blocks", {}).items()}
        if len(blocks.get("option0", b"")) < r2ctl.REPORT_LEN:
            raise RuntimeError(tr("в файле нет блока настроек"))

        def work():
            ok0 = dev.write_frame(r2ctl.option0_command(blocks["option0"]))
            ok1 = True
            if len(blocks.get("option1", b"")) >= r2ctl.REPORT_LEN:
                info = r2ctl.decode_option1(blocks["option1"])
                slots = [{"x": s["x"], "y": s["y"],
                          "rgb_num": int(s["rgb"][1:], 16)} for s in info["slots"]]
                frame = r2ctl.option1_command(blocks["option1"][1],
                                              info["active_slot"], slots)
                ok1 = dev.write_frame(frame)
            return ok0, ok1

        def done(result):
            ok0, ok1 = result
            self._status(trf("Копия применена: настройки={s}, DPI={d}",
                             s=ok0, d=ok1), P.OK)
            self.refresh()

        self._run(work, done)

    # ---------------------------------------------------------------- проверка
    def _check_i18n(self):
        """--check-i18n: вывести строки, для которых нет английского перевода."""
        lines = sorted(r2i18n.MISSING)
        text = "\n".join(lines) if lines else "все строки переведены"
        target = os.environ.get("R2I18N_CHECK")
        if target and target != "1":
            with open(target, "w", encoding="utf-8") as fh:
                fh.write(text + "\n")
        else:
            print(text)
        self.destroy()


def _paint_swatch(widget, value):
    text = (value or "").strip()
    if len(text) == 7 and text.startswith("#"):
        try:
            int(text[1:], 16)
        except ValueError:
            return
        widget.configure(bg=text)


def main():
    argv = sys.argv[1:]
    demo = "--demo" in argv
    theme = None
    lang = None
    page = "home"
    demo_keyboard = False
    demo_model = None
    demo_banner = False
    for i, arg in enumerate(argv):
        if arg == "--theme" and i + 1 < len(argv):
            theme = argv[i + 1]
        elif arg.startswith("--theme="):
            theme = arg.split("=", 1)[1]
        elif arg == "--lang" and i + 1 < len(argv):
            lang = argv[i + 1]
        elif arg.startswith("--lang="):
            lang = arg.split("=", 1)[1]
        elif arg == "--page" and i + 1 < len(argv):
            page = argv[i + 1]
        elif arg.startswith("--page="):
            page = arg.split("=", 1)[1]
        elif arg == "--demo-keyboard":
            demo_keyboard = True
        elif arg == "--demo-model" and i + 1 < len(argv):
            demo_model = argv[i + 1]
        elif arg.startswith("--demo-model="):
            demo_model = arg.split("=", 1)[1]
        elif arg == "--demo-banner":
            demo_banner = True
    app = App(demo=demo, theme=theme, lang=lang, demo_keyboard=demo_keyboard,
              page=page, demo_model=demo_model, demo_banner=demo_banner)
    # Первый запуск прямо из папки: кот сам появляется в меню и на столе.
    app.after(200, app.auto_shortcut)
    app.mainloop()
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:                  # noqa: BLE001
        pass
    raise SystemExit(main())
