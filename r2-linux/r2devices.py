# -*- coding: utf-8 -*-
"""r2devices — поиск клавиатуры рядом с мышью.

Мышь программа находит сама (интерфейс конфигурации 3151:402D), а клавиатуру
никто не опрашивает: у неё нет такого протокола. Поэтому здесь только
«опознание».

Linux: три источника, от точного к грубому.
  * дескриптор HID (`/sys/class/hidraw/hidrawN/device/report_descriptor`) —
    если в нём есть страница Generic Desktop и usage Keyboard, это клавиатура;
    так находится Redragon K552RGB-1, у которой USB-строка продукта —
    безликое «SONiX USB DEVICE»;
  * имя устройства ввода (`/sys/class/input/eventN/device/name`) — обычно там
    нормальная модель, а не строка чипа;
  * запасной путь — совпадение по известным словам в HID_NAME.

Windows: hid.dll через hidwin.py плюс имена USB-устройств из реестра — у
дешёвых клавиатур строка продукта в HID часто пустая, а в реестре имя есть.

Запуск для проверки:
    python3 r2devices.py
"""

import glob
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

WINDOWS = sys.platform.startswith("win")
MOUSE_VID = 0x3151          # ATTACK SHARK R2/R3 (и их приёмник)

# По этим словам узнаём «свою» клавиатуру, даже если модель названа иначе.
KEYBOARD_HINTS = (
    "redragon", "k552", "kumara", "dark avenger", "yaksa", "harpoon",
    "k556", "k580", "k617", "k630", "k631",
)

# Эти имена — не клавиатура, хотя в них бывает слово keyboard.
NOT_KEYBOARD = ("consumer control", "system control", "mouse", "pad")

# Известные платы: даже если строка продукта пустая, VID:PID всё скажет.
KNOWN_KEYBOARDS = {
    (0x0C45, 0x5104): "Redragon K552RGB-1",     # Microdia/SONiX Kumara
}

# Подпись для карточки: чип SONiX стоит в K552RGB-1, но строка продукта
# у неё безликая — показываем понятное имя вместо «SONiX USB DEVICE».
KNOWN_NAMES = {
    (0x0C45, 0x5104): "Redragon K552RGB-1",
    (0x0C45, 0x5004): "Redragon K552RGB-1 (SONiX)",
}

KEYBOARD_USAGE = (0x01, 0x06)   # Generic Desktop / Keyboard


def _hint(name):
    low = (name or "").lower()
    return any(word in low for word in KEYBOARD_HINTS)


def _accept(name, vid, pid=None):
    """Похоже ли устройство на клавиатуру (и не наша ли это мышь)."""
    if vid == MOUSE_VID:
        return False
    if not name:
        return False
    low = name.lower()
    if any(word in low for word in NOT_KEYBOARD):
        return False
    return _hint(name) or "keyboard" in low or "клавиатура" in low


def _nice(name, vid, pid):
    """Имя для карточки: понятное вместо строки чипа."""
    if vid is not None and (vid, pid) in KNOWN_NAMES:
        return KNOWN_NAMES[(vid, pid)]
    return name


def _read_text(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def _hid_usages(path):
    """Набор (usage page, usage) из дескриптора HID — короткий разбор."""
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError:
        return set()
    usages = set()
    page = 0
    index = 0
    size = len(data)
    while index < size:
        prefix = data[index]
        index += 1
        if prefix == 0xFE:                 # long item
            if index + 1 >= size:
                break
            length = data[index]
            index += 2 + length
            continue
        width = prefix & 0x03
        if width == 3:
            width = 4
        kind = (prefix >> 2) & 0x03
        tag = (prefix >> 4) & 0x0F
        if index + width > size:
            break
        value = int.from_bytes(data[index:index + width], "little") if width else 0
        index += width
        if kind == 0x01 and tag == 0x00:      # Usage Page (global)
            page = value & 0xFFFF
        elif kind == 0x02 and tag == 0x00:    # Usage (local)
            if width == 4:                    # расширенный usage: page+usage
                usages.add(((value >> 16) & 0xFFFF, value & 0xFFFF))
            else:
                usages.add((page, value & 0xFFFF))
    return usages


def _evdev_names(base="/sys/class/input"):
    """HID_PHYS → имя устройства ввода (там обычно настоящая модель)."""
    names = {}
    for event in sorted(glob.glob(os.path.join(base, "event*"))):
        data = _read_uevent(os.path.join(event, "device", "uevent"))
        phys = data.get("HID_PHYS") or data.get("HID_UNIQ") or ""
        name = _read_text(os.path.join(event, "device", "name"))
        if phys and name:
            names.setdefault(phys, name)
    return names


def _read_uevent(path):
    values = {}
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                key, _, value = line.strip().partition("=")
                if key:
                    values[key] = value
    except OSError:
        return values
    return values


def _linux_event_keyboards(base="/sys/class/input"):
    found = []
    for event in sorted(glob.glob(os.path.join(base, "event*"))):
        data = _read_uevent(os.path.join(event, "device", "uevent"))
        hid_name = data.get("HID_NAME", "").strip()
        ev_name = _read_text(os.path.join(event, "device", "name"))
        bus = vid = pid = None
        parts = data.get("HID_ID", "").split(":")
        if len(parts) == 3:
            try:
                bus, vid, pid = (int(part, 16) for part in parts)
            except ValueError:
                bus = vid = pid = None
        # имя из evdev обычно человеческое, HID_NAME — строка чипа
        name = ev_name or hid_name
        if not _accept(name, vid, pid) and not _accept(hid_name, vid, pid):
            continue
        name = _nice(ev_name or hid_name, vid, pid)
        found.append({
            "name": name,
            "vid": vid,
            "pid": pid,
            "bus": bus,
            "path": event,
            "chars": data.get("HID_PHYS") or data.get("HID_UNIQ") or "",
            "hint": _hint(name),
        })
    return found


def _linux_hidraw_keyboards(base="/sys/class/hidraw",
                            input_base="/sys/class/input"):
    """Основной путь: смотрим дескриптор HID, а имя берём из evdev."""
    names = _evdev_names(input_base)
    found = []
    for node in sorted(glob.glob(os.path.join(base, "hidraw*"))):
        data = _read_uevent(os.path.join(node, "device", "uevent"))
        hid_name = data.get("HID_NAME", "").strip()
        bus = vid = pid = None
        parts = data.get("HID_ID", "").split(":")
        if len(parts) == 3:
            try:
                bus, vid, pid = (int(part, 16) for part in parts)
            except ValueError:
                bus = vid = pid = None
        if vid == MOUSE_VID:
            continue
        phys = data.get("HID_PHYS") or data.get("HID_UNIQ") or ""
        name = names.get(phys) or hid_name
        low = (name + " " + hid_name).lower()
        if any(word in low for word in NOT_KEYBOARD):
            continue
        usages = _hid_usages(os.path.join(node, "device",
                                         "report_descriptor"))
        is_keyboard = (KEYBOARD_USAGE in usages
                       or (vid is not None and (vid, pid) in KNOWN_KEYBOARDS))
        if not (is_keyboard or _accept(name, vid, pid)
                or _accept(hid_name, vid, pid)):
            continue
        name = _nice(name, vid, pid)
        found.append({
            "name": name, "vid": vid, "pid": pid, "bus": bus,
            "path": node, "chars": phys,
            "hint": _hint(name),
        })
    return found


def _usb_names_from_registry():
    """Имена USB-устройств из реестра: (vid, pid, name, instance)."""
    import winreg

    result = []
    try:
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                              r"SYSTEM\CurrentControlSet\Enum\USB")
    except OSError:
        return result
    try:
        index = 0
        while True:
            try:
                key_name = winreg.EnumKey(root, index)
            except OSError:
                break
            index += 1
            if not key_name.startswith("VID_"):
                continue
            try:
                vid_text, pid_text = key_name.split("&")
                vid = int(vid_text.replace("VID_", ""), 16)
                pid = int(pid_text.replace("PID_", ""), 16)
            except ValueError:
                continue
            try:
                device = winreg.OpenKey(root, key_name)
            except OSError:
                continue
            try:
                sub = 0
                while True:
                    try:
                        instance = winreg.EnumKey(device, sub)
                    except OSError:
                        break
                    sub += 1
                    try:
                        entry = winreg.OpenKey(device, instance)
                    except OSError:
                        continue
                    try:
                        name = ""
                        for prop in ("DeviceDesc", "FriendlyName"):
                            try:
                                value, _kind = winreg.QueryValueEx(entry, prop)
                            except OSError:
                                continue
                            text = str(value)
                            if ";" in text:          # @input.inf,%x%;Имя
                                text = text.split(";", 1)[1]
                            if text and not text.startswith("@"):
                                name = text
                                break
                        if name:
                            result.append((vid, pid, name, instance))
                    finally:
                        entry.Close()
            finally:
                device.Close()
    finally:
        root.Close()
    return result


def _windows_keyboards():
    found = []
    try:
        import hidwin
        devices = hidwin.scan()
    except Exception:                  # noqa: BLE001 — без HID обойдёмся реестром
        devices = []

    for dev in devices:
        name = (dev.name or "").strip()
        if not name or dev.vid == MOUSE_VID:
            continue
        low = name.lower()
        if any(word in low for word in NOT_KEYBOARD):
            continue
        is_keyboard = dev.usage_page == 0x01 and dev.usage in (0x06, 0x80)
        if not (is_keyboard or _accept(name, dev.vid, dev.pid)):
            continue
        found.append({
            "name": name, "vid": dev.vid, "pid": dev.pid, "bus": None,
            "path": dev.path, "chars": "", "hint": _hint(name),
        })

    # Реестр добавляет те клавиатуры, у которых HID-строка продукта пустая.
    for vid, pid, name, instance in _usb_names_from_registry():
        if vid == MOUSE_VID:
            continue
        if not (_hint(name) or (vid, pid) in KNOWN_KEYBOARDS):
            continue
        if any(item["vid"] == vid and item["pid"] == pid for item in found):
            continue
        found.append({
            "name": name, "vid": vid, "pid": pid, "bus": None,
            "path": instance, "chars": "", "hint": True,
        })
    return found


def keyboards():
    """Список найденных клавиатур; «свои» (Redragon) идут первыми."""
    if WINDOWS:
        found = _windows_keyboards()
    else:
        found = _linux_event_keyboards() + _linux_hidraw_keyboards()

    unique = {}
    for item in found:
        key = (item["name"], item["vid"], item["pid"])
        unique.setdefault(key, item)
    ordered = sorted(unique.values(),
                     key=lambda item: (not item["hint"], item["name"].lower()))
    return ordered


def primary_keyboard(items=None):
    """Одна клавиатура для карточки: сначала Redragon, иначе первая."""
    items = keyboards() if items is None else items
    return items[0] if items else None


def label(item):
    """Короткая подпись: имя и VID:PID, если они известны."""
    if not item:
        return ""
    text = item["name"]
    if item.get("vid") is not None and item.get("pid") is not None:
        text += "  ·  %04X:%04X" % (item["vid"], item["pid"])
    return text


def demo_keyboard():
    """Клавиатура для --demo: чтобы карточка была видна без железа."""
    return {
        "name": "Redragon K552RGB-1", "vid": 0x0C45, "pid": 0x5004,
        "bus": 3, "path": "/dev/input/event9",
        "chars": "usb-0000:00:1a.0-1.4/input0", "hint": True,
    }


def main():
    items = keyboards()
    if not items:
        print("клавиатуры не найдены")
        return 1
    for item in items:
        mark = "*" if item["hint"] else " "
        print("%s %s" % (mark, label(item)))
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:                  # noqa: BLE001
        pass
    raise SystemExit(main())
