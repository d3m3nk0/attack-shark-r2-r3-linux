# -*- coding: utf-8 -*-
"""r2i18n — русский и английский интерфейс.

Русский текст в коде считается исходным. Английский берётся из словаря STR:
ключ — ровно та строка, которая стоит в интерфейсе. Так проще правки: видно,
что написано на экране, и не нужны отдельные коды для каждой надписи.

Статические надписи переводятся одним проходом по готовому окну
(translate_tree), динамические — через tr()/trf() в месте вывода.
"""

import re
import tkinter as tk

LANG = "ru"

CYRILLIC = re.compile(r"[А-Яа-яЁё]")

# Строки, которых нет в словаре: собираем для проверки (R2I18N_CHECK=1).
MISSING = set()


def set_lang(code):
    global LANG
    LANG = "en" if str(code).lower().startswith("en") else "ru"
    return LANG


def lang():
    return LANG


def is_en():
    return LANG == "en"


def tr(text):
    """Перевод одной строки. Неизвестная строка возвращается как есть."""
    if LANG != "en" or not isinstance(text, str) or not text:
        return text
    value = STR.get(text)
    if value is None:
        if CYRILLIC.search(text):
            MISSING.add(text)
        return text
    return value


def trf(template, **values):
    """Перевод шаблона с подстановкой: trf("{v} Гц", v=500)."""
    return tr(template).format(**values)


def translate_tree(root):
    """Перевести все надписи в уже собранном окне (Label, Button, ...)."""
    if LANG != "en":
        return
    classes = ("Label", "Button", "Checkbutton", "Radiobutton",
               "TButton", "TLabelframe")
    stack = [root]
    while stack:
        widget = stack.pop()
        try:
            stack.extend(widget.winfo_children())
            name = widget.winfo_class()
        except tk.TclError:
            continue
        if name not in classes:
            continue
        try:
            text = widget.cget("text")
        except tk.TclError:
            continue
        if not text:
            continue
        new = tr(text)
        if new != text:
            try:
                widget.configure(text=new)
            except tk.TclError:
                pass


STR = {
    # ---------------------------------------------------------- каркас окна
    "ATTACK SHARK — настройка": "ATTACK SHARK — setup",
    " (демо)": " (demo)",
    "кнопка {n}": "button {n}",
    "{pid}  ·  прошивка {fw}": "{pid}  ·  firmware {fw}",
    "определена автоматически": "detected automatically",
    "УСТРОЙСТВО": "DEVICE",
    "Главная": "Home",
    "Настройки": "Settings",
    "DPI и сенсор": "DPI & sensor",
    "Кнопки": "Buttons",
    "О мыши": "About the mouse",
    "Восстановить": "Restore",
    "Копия": "Backup",
    "Обновить": "Refresh",
    "ДЕМО": "DEMO",
    "демо-режим": "demo mode",
    "поиск мыши…": "searching for the mouse…",
    "Готово": "Ready",
    "нет мыши": "no mouse",
    "нет доступа": "no access",
    "Светлая тема": "Light theme",
    "Тёмная тема": "Dark theme",
    "Язык": "Language",
    "R2 / R3 · конфигуратор": "R2 / R3 · configurator",

    # ---------------------------------------------------------- главная
    "Всё под контролем": "Everything under control",
    "Настройки читаются прямо с приёмника, без фирменного драйвера. "
    "Переключите тему или язык в шапке — кот подстроится под фон.":
        "Settings are read straight from the receiver, no vendor driver "
        "needed. Switch the theme or language in the header — the cat "
        "follows the background.",
    "МЫШЬ": "MOUSE",
    "КЛАВИАТУРА": "KEYBOARD",
    "не найдена — подключите приёмник": "not found — plug in the receiver",
    "не найдена — подключите клавиатуру": "not found — plug in the keyboard",
    "Открыть настройки": "Open settings",
    "Открыть DPI": "Open DPI",
    "Клавиатура и мышь определяются сами": "Mouse and keyboard are detected automatically",
    "подключена": "connected",
    "не подключена": "not connected",
    "прошивка": "firmware",
    "приёмник": "receiver",

    # ---------------------------------------------------------- ярлыки
    "Ярлык в меню и на столе": "Shortcut in menu & desktop",
    "Убрать ярлыки": "Remove shortcuts",
    "Ярлык готов": "Shortcut ready",
    "Ярлык создан: меню и рабочий стол": "Shortcut created: menu and desktop",
    "Ярлык добавлен в меню и на рабочий стол":
        "Shortcut added to the menu and desktop",
    "Убрано ярлыков: {n}": "Shortcuts removed: {n}",
    "ярлыки .desktop — только в Linux": ".desktop shortcuts are Linux only",
    "ярлыки: меню и рабочий стол · {where}": "shortcuts: menu and desktop · {where}",
    "ярлык: только меню": "shortcut: menu only",
    "ярлык: только рабочий стол": "shortcut: desktop only",
    "ярлык: меню системный (install.sh)":
        "shortcut: system menu entry (install.sh)",
    "ярлыков нет — создаются кнопкой справа":
        "no shortcuts yet — use the button on the right",

    # ---------------------------------------------------------- настройки
    "ОПРОС И КЛИК": "POLLING & CLICK",
    "частота, антидребезг": "rate, debounce",
    "Частота опроса": "Polling rate",
    "Антидребезг": "Debounce",
    "Прямая коррекция (angle snap)": "Angle snap (straight-line correction)",
    "Сглаживание (motion sync)": "Motion sync (smoothing)",
    "СЕНСОР": "SENSOR",
    "Высота отрыва": "Lift-off height",
    "Чувствительность X": "X sensitivity",
    "Чувствительность Y": "Y sensitivity",
    "ПОДСВЕТКА": "LIGHTING",
    "экспериментально": "experimental",
    "Подсветка включена": "Lighting on",
    "Тип": "Type",
    "Яркость": "Brightness",
    "Скорость": "Speed",
    "Цвет": "Colour",
    "СОН И ПРОЧЕЕ": "SLEEP & MISC",
    "только чтение": "read only",
    "2.4 ГГц": "2.4 GHz",
    "Питание": "Power",
    "Профиль": "Profile",
    "Энергосбережение": "Power saving",
    "Сенсор 8K": "Sensor 8K",
    "Колесо → кнопка": "Wheel → button",
    "Кнопка → колесо": "Button → wheel",
    "с — до сна, мин — глубокий сон": "s — idle sleep, min — deep sleep",
    "Записать настройки": "Write settings",
    "зарядка": "charging",
    "от батареи": "on battery",
    "да": "yes",
    "нет": "no",

    # ---------------------------------------------------------- DPI
    "Шесть ступеней чувствительности": "Six sensitivity stages",
    "ТАБЛИЦА DPI": "DPI TABLE",
    "слоты 1–6": "slots 1–6",
    "Цвет LED": "LED colour",
    "уровень": "level",
    "Быстро:": "Quick:",
    "Записать DPI": "Write DPI",
    "слоты 2–6 пусты (0)": "slots 2–6 are empty (0)",
    "заполнено слотов: {n}": "slots filled: {n}",

    # ---------------------------------------------------------- кнопки/состояние
    "МАТРИЦА КНОПОК": "BUTTON MATRIX",
    "как отдаёт мышь": "as reported by the mouse",
    "КНОПКА        ИНДЕКС   КОД": "BUTTON        INDEX    CODE",
    "матрица кнопок недоступна": "the button matrix is unavailable",
    "СОСТОЯНИЕ": "STATE",
    "прочитано с устройства": "read from the device",
    "левая": "left",
    "правая": "right",
    "средняя": "middle",
    "вперёд": "forward",
    "назад": "back",

    # ---------------------------------------------------------- строки состояния
    "профиль": "profile",
    "частота опроса": "polling rate",
    "антидребезг": "debounce",
    "высота отрыва": "lift-off height",
    "чувствительность X/Y": "X/Y sensitivity",
    "тип подсветки": "lighting type",
    "яркость / скорость": "brightness / speed",
    "цвет": "colour",
    "сон 2.4G": "2.4G sleep",
    "глубокий сон": "deep sleep",
    "энергосбережение": "power saving",
    "зарядка (состояние)": "charging state",
    "Понятно": "Got it",
    "Не получилось": "Something went wrong",
    "Ошибка: {err}": "Error: {err}",
    "Обмен с устройством…": "Talking to the device…",
    "Сначала нажмите «Обновить»": "Press Refresh first",
    "Сначала подключите мышь и нажмите «Обновить».":
        "Connect the mouse and press Refresh first.",
    "Мышь не ответила на чтение настроек.":
        "The mouse did not answer the settings read.",
    "Приёмник не дал отправить кадр настроек.":
        "The receiver refused the settings frame.",
    "Приёмник не дал отправить таблицу DPI.":
        "The receiver refused the DPI table.",
    "Записано, но прочитать обратно не удалось":
        "Written, but the read-back failed",
    "Настройки прочитаны": "Settings read",
    "Демо-режим: запись отключена, запустите без --demo":
        "Demo mode: writing is disabled, run without --demo",
    "Мышь подключена, но нет доступа к hidraw":
        "The mouse is connected, but hidraw is not accessible",
    "Узел {path} закрыт без root{reason}.":
        "Node {path} is closed without root{reason}.",
    "Тот же приёмник виден ещё в {n} узлах.":
        "The same receiver appears in {n} more nodes.",
    "Правило ставится один раз — пароль спросит pkexec.":
        "The rule is installed once — pkexec will ask for the password.",
    "Дать доступ": "Grant access",
    "Нет grant.sh": "No grant.sh found",
    "Рядом с r2gui.py нет grant.sh и файла правил.\n"
    "Установите всё вручную: sudo bash install.sh":
        "grant.sh and the rules file are missing next to r2gui.py.\n"
        "Install them manually: sudo bash install.sh",
    "Нужны права root": "Root access required",
    "В системе нет pkexec. Выполните в терминале:\n\n    sudo bash {path}\n\n"
    "и переподключите приёмник.":
        "There is no pkexec on this system. Run in a terminal:\n\n    sudo bash {path}\n\n"
        "and reconnect the receiver.",
    "Запрашиваю права через pkexec…": "Asking for privileges via pkexec…",
    "Правило установлено — проверяю мышь…":
        "Rule installed — checking the mouse…",
    "Правило не установлено": "The rule was not installed",
    "Записано: опрос {hz} Гц, антидребезг {ms} мс, отрыв {lift}":
        "Written: {hz} Hz polling, {ms} ms debounce, {lift} lift-off",
    "DPI записаны. Активная ступень: {dpi}":
        "DPI written. Active stage: {dpi}",
    "Ступень {n}: нужны числа в X и Y.": "Stage {n}: X and Y must be numbers.",
    "Копия сохранена: {name}": "Backup saved: {name}",
    "Копия применена: настройки={s}, DPI={d}":
        "Backup applied: settings={s}, DPI={d}",
    "Сохранить резервную копию": "Save a backup",
    "Открыть резервную копию": "Open a backup",
    "в файле нет блока настроек": "the file has no settings block",
    "нет доступа к узлу hidraw": "no access to the hidraw node",
    "нет доступа к {path}": "no access to {path}",
    "нет доступа к hidraw — нужно udev-правило":
        "hidraw is not accessible — a udev rule is needed",
    "Мышь не найдена.\n\nПроверьте, что R2/R3 подключена, и выполните\n"
    "    python3 r2ctl.py detect":
        "No mouse found.\n\nCheck that the R2/R3 is connected and run\n"
        "    python3 r2ctl.py detect",

    # ---------------------------------------------------------- единицы и шаблоны
    "{v} Гц": "{v} Hz",
    "{v} мс": "{v} ms",
    "{v} мм": "{v} mm",
    "{v} с": "{v} s",
    "{s} с / {m} мин": "{s} s / {m} min",
}
