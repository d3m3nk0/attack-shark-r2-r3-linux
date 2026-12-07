#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
r2ctl — настройка мышей ATTACK SHARK R2 / R3 (семейство PAN1080, `3151:402D`).

Протокол восстановлен из распакованного драйвера `Attack Shark Driver v4`
и проверен на живом устройстве. Подробности: docs/pan1080-protocol.md

Без Wine, без root (после udev-правила), без внешних зависимостей —
только стандартная библиотека Python 3.
"""

import base64
import argparse
import glob
import json
import os
import re
import struct
import sys
import time

try:  # fcntl есть только на POSIX; без него работает только selftest
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None

# ---------------------------------------------------------------- устройства

VID_ATTACK_SHARK = 0x3151
PAN1080_PIDS = {
    0x402D: "ATTACK SHARK R2/R3 — 2.4 ГГц приёмник",
    0x4026: "ATTACK SHARK R2/R3 — провод/иная личность",
}
RY6601_PIDS = {
    0x503D: "ATTACK SHARK R2 (ревизия RY6601) — 2.4 ГГц приёмник",
    0x5043: "ATTACK SHARK R2 (ревизия RY6601) — провод",
}

KNOWN_KEYBOARD_VIDS = {
    0x0C45: "Microdia / SONiX (Redragon K552RGB-1 и др.)",
    0x320F: "Evision v2",
}

# ---------------------------------------------------------------- hidraw ioctl

HID_MAX_DESCRIPTOR_SIZE = 4096

HIDIOCGRAWINFO = 0x80084803
HIDIOCGRAWNAME = 0x80000000 | (128 << 16) | (ord("H") << 8) | 0x04
HIDIOCGRDESCSIZE = 0x80044801
# struct hidraw_report_descriptor = u32 size + u8 value[HID_MAX_DESCRIPTOR_SIZE],
# то есть 4100 байт. Размер в номере ioctl обязан быть 4100: ядро сравнивает
# номер целиком, и вариант с 4096 отвечает ENOTTY (дескриптор не читался).
HIDIOCGRDESC = 0x80000000 | ((4 + HID_MAX_DESCRIPTOR_SIZE) << 16) | (ord("H") << 8) | 0x02
HIDIOCGRDESC_ALT = 0x80000000 | (HID_MAX_DESCRIPTOR_SIZE << 16) | (ord("H") << 8) | 0x02


def _HIDIOCSFEATURE(n):
    return ((3 << 30) | (n << 16) | (ord("H") << 8) | 0x06)


def _HIDIOCGFEATURE(n):
    return ((3 << 30) | (n << 16) | (ord("H") << 8) | 0x07)


REPORT_LEN = 64

# --- команды семейства PAN1080 -------------------------------------------
CMD_GET_REV = 0x80
CMD_SET_REPORT = 0x04
CMD_SET_PROFILE = 0x05
CMD_GET_INFOR = 0x8F
CMD_GET_KEYMATRIX = 0xD0
CMD_SET_KEYMATRIX = 0x50
CMD_GET_OPTION0 = 0xD3
CMD_SET_OPTION0 = 0x53
CMD_GET_OPTION1 = 0xD4
CMD_SET_OPTION1 = 0x54
CMD_GET_RECOIL = 0xE0

# --- смещения в блоке параметров 0 ---------------------------------------
OFF_PROFILE = 8
OFF_POLLING = 9
OFF_DEBOUNCE = 10
OFF_FLAGS = 12
OFF_LIGHT = 24
OFF_LOGO = 32
OFF_SLEEP = 40
OFF_XSENS = 50
OFF_YSENS = 51
OFF_LIFT = 52
OFF_ANGLE = 53
OFF_FPS = 54
OFF_CHARGING = 60

FLAG_LIGHT_ON = 1 << 0
FLAG_WHEEL_LIGHT_OFF = 1 << 1
FLAG_SMOOTH = 1 << 2
FLAG_LED_SELECT = 1 << 3
FLAG_POWER_SAVE = 1 << 4

POLLING_CODES = {8000: 0x81, 4000: 0x82, 2000: 0x84, 1000: 0x01, 500: 0x02, 250: 0x04, 125: 0x08}
POLLING_FROM_CODE = {v: k for k, v in POLLING_CODES.items()}

# --- тайминги и коды приёмника 2.4G (из драйвера) ---
INTERVAL_24G = 0.010   # INTERVAL_24G_TIME
CHECK_DELAY = 0.100    # шаг ожидания canSend/canRead
CHECK_TRIES = 5
SETTLE_AFTER_WRITE = 0.15   # vendorSleep после записи
DEV_MOUSE = 5          # payload для 0xF6
DEV_KEYBOARD = 10

LOD_CODES = {0.7: 0x00, 1.0: 0x01, 2.0: 0x02}
LOD_FROM_CODE = {v: k for k, v in LOD_CODES.items()}


# ---------------------------------------------------------------- кадр


def make_frame(cmd, params=b"", data=None):
    """64-байтный логический кадр: команда, параметры, контрольная сумма."""
    frame = bytearray(REPORT_LEN)
    frame[0] = cmd & 0xFF
    for i, b in enumerate(params[:6]):
        frame[1 + i] = b
    frame[7] = (0xFF - (sum(frame[0:7]) & 0xFF)) & 0xFF
    if data:
        chunk = data[: REPORT_LEN - 8]
        frame[8 : 8 + len(chunk)] = chunk
    return bytes(frame)


def frame_from_block(cmd, block):
    """Собрать SET-кадр из прочитанного блока, сохранив параметры и данные."""
    frame = bytearray(REPORT_LEN)
    frame[0] = cmd & 0xFF
    frame[1:7] = block[1:7]
    frame[8:] = block[8:]
    frame[7] = (0xFF - (sum(frame[0:7]) & 0xFF)) & 0xFF
    return bytes(frame)


def checksum_ok(frame):
    return len(frame) >= 8 and ((sum(frame[0:7]) + frame[7]) & 0xFF) == 0xFF


# ---------------------------------------------------------------- транспорт


class HidTransportBase:
    """Логика диалога с устройством, независимая от ОС.

    Наследник реализует probe/open/close/set_feature/get_feature,
    а рукопожатие, повторы и разбор ответа остаются здесь.
    """

    def set_feature(self, logical64):
        raise NotImplementedError

    def get_feature(self):
        raise NotImplementedError

    # --- рукопожатие ---
    # --- обмен с приёмником 2.4G (как в штатном драйвере) ---
    # --- обмен с приёмником 2.4G (как в штатном драйвере) ---
    def _status_packet(self):
        """Пакет 0xF7: [0] canRead, [5] canSend, [6] кто отвечает."""
        self.set_feature(make_frame(0xF7))
        time.sleep(INTERVAL_24G)
        return self.get_feature()

    def _status(self):
        packet = self._status_packet()
        if not packet or len(packet) < 9:
            return None
        return {
            "can_read": packet[0] == 1,
            "can_send": packet[5] == 1,
            "source": packet[6],
        }

    def _drain(self, limit=6):
        """Забрать из очереди всё, что там лежит.

        После записи приёмник держит непрочитанный пакет и не даёт передавать.
        """
        for _ in range(limit):
            status = self._status()
            if not status or not status["can_read"]:
                return True
            self.set_feature(make_frame(0xFC))
            time.sleep(INTERVAL_24G)
            self.get_feature()
        return False

    def _wait_flag(self, key, tries=CHECK_TRIES, delay=CHECK_DELAY):
        for _ in range(tries):
            time.sleep(delay)
            status = self._status()
            if status and status[key]:
                return True
        return False

    def _select_device(self, dev_id=DEV_MOUSE):
        """0xF6: переключить приёмник на нужное устройство (5 — мышь)."""
        if getattr(self, "_current_dev", None) == dev_id:
            return True
        self.set_feature(make_frame(0xF6, bytes([dev_id])))
        self._current_dev = dev_id
        time.sleep(INTERVAL_24G)
        return True

    def send_cmd(self, frame, dev_id=DEV_MOUSE, tries=8):
        """Отправить кадр, когда приёмник разрешит передачу."""
        for attempt in range(2):
            for _ in range(tries):
                self._drain()
                if not self._wait_flag("can_send", tries=1):
                    continue
                self._select_device(dev_id)
                time.sleep(0.01)
                self.set_feature(frame)
                return True
            if attempt == 0:
                self.reset()
        return False

    def read_reply(self, tries=25):
        """Забрать ответ, когда приёмник сообщит о готовности данных."""
        time.sleep(0.12)   # дать радиоканалу доехать
        for _ in range(tries):
            if not self._wait_flag("can_read", tries=1):
                continue
            self.set_feature(make_frame(0xFC))
            time.sleep(INTERVAL_24G)
            return self.get_feature()
        return None

    def read_block(self, cmd, params=b"", expect_echo=True, tries=5):
        """Прочитать блок. Приёмник иногда залипает на ~1 с — даём паузу."""
        for _ in range(tries):
            try:
                self._drain()
                if not self.send_cmd(make_frame(cmd, params)):
                    self.reset()
                    continue
                reply = self.read_reply()
            except OSError:
                # узел мог быть не тем интерфейсом или устройство ушло —
                # отвечаем «нет ответа», а не падаем трейсбеком
                try:
                    self.reset()
                except OSError:
                    return None
                continue
            if reply is None:
                try:
                    self.reset()
                except OSError:
                    return None
                continue
            if not expect_echo or reply[0] == cmd:
                return reply
            try:
                self.reset()
            except OSError:
                return None
        return None

    def reset(self):
        """Переоткрыть устройство. Снимает залипание приёмника."""
        try:
            self.close()
        except Exception:
            pass
        time.sleep(0.3)
        self._current_dev = None
        self.open()
        return self

    def write_frame(self, frame, tries=2):
        """Отправить готовый кадр и дать устройству успокоиться."""
        for _ in range(tries):
            if self.send_cmd(frame):
                time.sleep(SETTLE_AFTER_WRITE)
                self._drain()
                return True
        return False

    def write_block(self, cmd, block, expect_echo=False, tries=2):
        """SET-кадр. Ответа устройство не даёт — проверять надо чтением."""
        for _ in range(tries):
            if self.send_cmd(frame_from_block(cmd, block)):
                time.sleep(SETTLE_AFTER_WRITE)
                self._drain()
                return True
        return False


class HidrawDevice(HidTransportBase):
    def __init__(self, path):
        self.path = path
        self.fd = None
        self.vid = None
        self.pid = None
        self.bustype = None
        self.name = ""
        self.phys = ""
        self.usage_pairs = []
        self.desc_size = 0
        self.desc_bytes = b""
        self.desc_error = ""

    def probe(self):
        self.phys = sysfs_phys(self.path)
        fd = os.open(self.path, os.O_RDONLY | os.O_NONBLOCK)
        try:
            # struct hidraw_devinfo { __u32 bustype; __s16 vendor; __s16 product; }
            info = fcntl.ioctl(fd, HIDIOCGRAWINFO, bytes(8))
            self.bustype, vendor, product = struct.unpack("<Ihh", info[:8])
            self.vid, self.pid = vendor & 0xFFFF, product & 0xFFFF
            try:
                buf = bytearray(128)
                fcntl.ioctl(fd, HIDIOCGRAWNAME, buf)
                self.name = buf.split(b"\x00")[0].decode("utf-8", "replace")
            except OSError:
                pass
            try:
                self.desc_size = struct.unpack(
                    "<I", fcntl.ioctl(fd, HIDIOCGRDESCSIZE, bytes(4)))[0]
                if 0 < self.desc_size <= HID_MAX_DESCRIPTOR_SIZE:
                    self.desc_bytes = self._descriptor_via_ioctl(fd) or b""
                    if not self.desc_bytes:
                        self.desc_bytes = self._descriptor_via_sysfs() or b""
                    self.usage_pairs = parse_report_descriptor(self.desc_bytes)
                    if not self.desc_bytes:
                        self.desc_error = "дескриптор не прочитан"
                    elif not self.usage_pairs:
                        self.desc_error = "дескриптор прочитан, но usages не разобраны"
                else:
                    self.desc_error = f"размер дескриптора вне диапазона: {self.desc_size}"
            except OSError as exc:
                self.desc_error = exc.strerror or str(exc)
        finally:
            os.close(fd)
        return self

    def _descriptor_via_ioctl(self, fd):
        """HIDIOCGRDESC требует, чтобы size в структуре был задан ДО вызова.

        Если size = 0, ядро не возвращает ошибку, а просто копирует 0 байт —
        именно поэтому раньше приходили нули при «успешном» ioctl.
        """
        for cmd in (HIDIOCGRDESC, HIDIOCGRDESC_ALT):
            buf = bytearray(4 + HID_MAX_DESCRIPTOR_SIZE)
            struct.pack_into("<I", buf, 0, HID_MAX_DESCRIPTOR_SIZE - 1)
            try:
                fcntl.ioctl(fd, cmd, buf)
            except OSError:
                continue
            data = bytes(buf[4 : 4 + self.desc_size])
            if data and any(data):
                return data
        return b""

    def _descriptor_via_sysfs(self):
        """Запасной путь: /sys/class/hidraw/hidrawN/device/report_descriptor."""
        path = os.path.join(
            "/sys/class/hidraw", os.path.basename(self.path), "device", "report_descriptor")
        try:
            with open(path, "rb") as fh:
                data = fh.read(HID_MAX_DESCRIPTOR_SIZE)
        except OSError:
            return b""
        return data if data and any(data) else b""

    @property
    def iface(self):
        """Номер HID-интерфейса из HID_PHYS (.../inputN) или None."""
        return iface_index(self.phys)

    def open(self):
        self.fd = os.open(self.path, os.O_RDWR)
        return self

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def set_feature(self, logical64):
        last = None
        for with_id in (True, False):
            buf = bytearray((b"\x00" if with_id else b"") + logical64)
            try:
                fcntl.ioctl(self.fd, _HIDIOCSFEATURE(len(buf)), buf)
                return
            except OSError as exc:
                last = exc
        raise last

    def get_feature(self):
        last = None
        for with_id in (True, False):
            buf = bytearray(REPORT_LEN + (1 if with_id else 0))
            try:
                fcntl.ioctl(self.fd, _HIDIOCGFEATURE(len(buf)), buf)
                return bytes(buf[1:]) if with_id else bytes(buf)
            except OSError as exc:
                last = exc
        raise last


def parse_report_descriptor(desc):
    pairs = []
    usage_page = 0
    i = 0
    n = len(desc)
    while i < n:
        b = desc[i]
        if b == 0xFE:
            if i + 1 >= n:
                break
            size = desc[i + 1]
            i += 3 + size
            continue
        size = (0, 1, 2, 4)[b & 0x03]
        tag = (b >> 4) & 0x0F
        typ = (b >> 2) & 0x03
        data = desc[i + 1 : i + 1 + size]
        i += 1 + size
        if typ == 1 and tag == 0 and size:
            usage_page = int.from_bytes(data, "little")
        elif typ == 2 and tag == 0 and size:
            value = int.from_bytes(data, "little")
            if size == 4:
                pairs.append(((value >> 16) & 0xFFFF, value & 0xFFFF))
            else:
                pairs.append((usage_page, value))
    return pairs


# ---------------------------------------------------------------- поиск


UNREADABLE = []  # узлы, которые есть в системе, но не открываются без root


def sysfs_info(hidraw_path):
    """VID/PID/имя узла из /sys — читается без прав на сам /dev/hidrawN."""
    base = "/sys/class/hidraw/%s/device" % os.path.basename(hidraw_path)
    vid = pid = None
    try:
        with open(os.path.join(base, "uevent"), "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if line.startswith("HID_ID="):
                    parts = line.strip().split("=", 1)[1].split(":")
                    if len(parts) == 3:
                        vid, pid = int(parts[1], 16), int(parts[2], 16)
    except OSError:
        pass
    name = ""
    try:
        with open(os.path.join(base, "name"), "r", encoding="utf-8", errors="replace") as fh:
            name = fh.read().strip()
    except OSError:
        pass
    return vid, pid, name


def sysfs_phys(hidraw_path):
    """HID_PHYS узла: 'usb-.../input2' — по нему виден номер HID-интерфейса."""
    base = "/sys/class/hidraw/%s/device" % os.path.basename(hidraw_path)
    try:
        with open(os.path.join(base, "uevent"), "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if line.startswith("HID_PHYS="):
                    return line.strip().split("=", 1)[1]
    except OSError:
        pass
    return ""


def iface_index(phys):
    m = re.search(r"input(\d+)$", phys or "")
    return int(m.group(1)) if m else None


def scan():
    devices = []
    del UNREADABLE[:]
    for path in sorted(glob.glob("/dev/hidraw*")):
        dev = HidrawDevice(path)
        try:
            dev.probe()
        except OSError as exc:
            vid, pid, name = sysfs_info(path)
            UNREADABLE.append(
                {
                    "path": path,
                    "vid": vid,
                    "pid": pid,
                    "name": name,
                    "error": exc.strerror or str(exc),
                }
            )
            continue
        devices.append(dev)
    return devices


def is_config_iface(dev):
    return (dev.vid == VID_ATTACK_SHARK and dev.pid in PAN1080_PIDS
            and (0xFFFF, 0x0002) in dev.usage_pairs)


VENDOR_USAGE_MIN = 0xFF00


def _has_vendor_usage(dev):
    return any(up >= VENDOR_USAGE_MIN for up, _u in dev.usage_pairs)


CONFIG_IFACE_HINT = 2   # в веб-драйвере интерфейс конфигурации — MI_02


def find_mice(devices):
    """Узлы конфигурации PAN1080.

    1) точное совпадение usage page FFFF / usage 0002;
    2) vendor-коллекция по дескриптору;
    3) единственный узел ATTACK SHARK;
    4) узел интерфейса 2 (MI_02, как в веб-драйвере).
    """
    family = [d for d in devices
              if d.vid == VID_ATTACK_SHARK and d.pid in PAN1080_PIDS]
    strict = [d for d in family if is_config_iface(d)]
    if strict:
        return strict
    loose = [d for d in family if _has_vendor_usage(d)]
    if loose:
        return loose[:1]
    if len(family) == 1:
        return family[:1]
    hinted = [d for d in family if d.iface == CONFIG_IFACE_HINT]
    return hinted[:1]


def classify(dev):
    if dev.pid in PAN1080_PIDS:
        return PAN1080_PIDS[dev.pid] + " — поддерживается"
    if dev.pid in RY6601_PIDS:
        return RY6601_PIDS[dev.pid] + " — другая карта команд, используйте KZ Control"
    if dev.vid == VID_ATTACK_SHARK:
        return "ATTACK SHARK, неизвестный PID — нужен анализ"
    if dev.vid in KNOWN_KEYBOARD_VIDS:
        return f"Клавиатура: {KNOWN_KEYBOARD_VIDS[dev.vid]}"
    return ""


def _argv_sub(argv):
    """Имя подкоманды из argv — чтобы подсказать ту же команду через sudo."""
    known = {"detect", "selftest", "info", "buttons", "set", "dpi", "backup", "restore"}
    for token in argv[1:]:
        if token in known:
            return token
    return "info"


def _open(args):
    devices = scan()
    mice = find_mice(devices)

    if args.path:
        dev = HidrawDevice(args.path).probe()
        target = dev
    elif args.index is not None:
        if not mice:
            raise SystemExit("Мышь не найдена. Запустите `r2ctl detect`.")
        if args.index >= len(mice):
            raise SystemExit(f"Есть только {len(mice)} мышь(и), индекс {args.index} вне диапазона.")
        target = mice[args.index]
    else:
        if not mice:
            blocked = [u for u in UNREADABLE if u["vid"] == VID_ATTACK_SHARK]
            if blocked:
                raise SystemExit(
                    "Мышь подключена, но её узел закрыт без root:\n"
                    + "\n".join(
                        f"  {u['path']}  {u['vid']:04X}:{u['pid']:04X}  ({u['error']})"
                        for u in blocked
                    )
                    + "\n\nПостоянно:\n"
                    "    sudo bash install.sh   (затем переподключить приёмник)\n"
                    "Разово:\n"
                    "    sudo python3 r2ctl.py " + _argv_sub(sys.argv)
                )
            raise SystemExit(
                "Интерфейс конфигурации ATTACK SHARK не найден.\n"
                "Проверьте `r2ctl detect` и udev-правило (см. README)."
            )
        target = mice[0]

    try:
        target.open()
    except PermissionError:
        raise SystemExit(
            f"Нет прав на {target.path}.\n\n"
            "Постоянно:\n"
            "    sudo bash install.sh   (затем переподключить приёмник)\n"
            "Разово:\n"
            "    sudo python3 r2ctl.py " + _argv_sub(sys.argv)
        )
    return target


# ---------------------------------------------------------------- декодирование


def decode_option0(b):
    flags = b[OFF_FLAGS] | (b[OFF_FLAGS + 1] << 8)
    sleep = b[OFF_SLEEP : OFF_SLEEP + 8]
    light = b[OFF_LIGHT : OFF_LIGHT + 8]
    return {
        "profile": b[OFF_PROFILE],
        "polling_hz": POLLING_FROM_CODE.get(b[OFF_POLLING], f"код 0x{b[OFF_POLLING]:02X}"),
        "debounce_ms": b[OFF_DEBOUNCE],
        "light_on": bool(flags & FLAG_LIGHT_ON),
        "wheel_light_off": bool(flags & FLAG_WHEEL_LIGHT_OFF),
        "motion_sync": bool(flags & FLAG_SMOOTH),
        "led_select": bool(flags & FLAG_LED_SELECT),
        "power_save": bool(flags & FLAG_POWER_SAVE),
        "button_change": b[14],
        "wheel_to_button": b[15],
        "button_to_wheel": b[16],
        "light": {
            "type": light[0],
            "speed": light[1],
            "brightness": light[2],
            "mode_byte": light[3],
            "rgb": list(light[4:7]),
        },
        "sleep": {
            "bt_s": int.from_bytes(sleep[0:2], "little"),
            "bt_deep_s": int.from_bytes(sleep[2:4], "little"),
            "w24_s": int.from_bytes(sleep[4:6], "little"),
            "w24_deep_s": int.from_bytes(sleep[6:8], "little"),
        },
        "x_sensitivity": b[OFF_XSENS],
        "y_sensitivity": b[OFF_YSENS],
        "lift_off": b[OFF_LIFT],
        "angle_snap": b[OFF_ANGLE] == 1,
        "sensor_fps": bool(b[OFF_FPS] & 0x01),
        "charging": bool(b[OFF_CHARGING]),
    }


def option0_command(block, **changes):
    """Собрать кадр 0x53 ровно так, как это делает штатный драйвер.

    Взято из CommonMsPan1080.setMouseOption0 (dist/js/20f1cd30.js):
    байты 8..63 заполняются полями, 17=0xFF и 18=0x08 — константы драйвера,
    которые он пишет при каждом сохранении. Поэтому «записать как прочитали»
    неверно: байты 17/18 надо приводить к константам.
    """
    if len(block) < REPORT_LEN:
        raise ValueError("блок короче 64 байт")

    frame = bytearray(REPORT_LEN)
    frame[0] = CMD_SET_OPTION0

    frame[OFF_PROFILE] = block[OFF_PROFILE]
    frame[OFF_POLLING] = block[OFF_POLLING]
    frame[OFF_DEBOUNCE] = block[OFF_DEBOUNCE]
    frame[11] = 0
    frame[OFF_FLAGS] = block[OFF_FLAGS]
    frame[OFF_FLAGS + 1] = block[OFF_FLAGS + 1]
    frame[14] = block[14]
    frame[15] = block[15]
    frame[16] = block[16]
    frame[17] = 0xFF
    frame[18] = 0x08
    frame[24:32] = block[24:32]   # свет
    frame[32:40] = block[32:40]   # логотип
    frame[40:48] = block[40:48]   # таймауты сна
    frame[50] = block[50]         # чувствительность X
    frame[51] = block[51]         # чувствительность Y
    frame[52] = block[52]         # высота отрыва
    frame[53] = block[53]         # angle snap
    frame[54:60] = block[54:60]   # цвета заряда, [54] перекрыт флагом FPS
    frame[60] = block[60]         # индикация зарядки

    allowed = {
        "profile": OFF_PROFILE,
        "polling": OFF_POLLING,
        "debounce": OFF_DEBOUNCE,
        "button_change": 14,
        "wheel_to_button": 15,
        "button_to_wheel": 16,
        "x_sens": OFF_XSENS,
        "y_sens": OFF_YSENS,
        "lift_off": OFF_LIFT,
        "angle_snap": OFF_ANGLE,
        "charging": OFF_CHARGING,
    }
    for key, value in changes.items():
        if key in allowed:
            frame[allowed[key]] = value & 0xFF
        elif key == "flags":
            frame[OFF_FLAGS] = value & 0xFF
            frame[OFF_FLAGS + 1] = (value >> 8) & 0xFF
        elif key == "fps":
            frame[OFF_FPS] = 1 if value else 0
        else:
            raise ValueError(f"неизвестное поле: {key}")

    frame[7] = (0xFF - (sum(frame[0:7]) & 0xFF)) & 0xFF
    return bytes(frame)


def option1_command(profile, active, slots):
    """Собрать кадр 0x54 ровно как CommonMsPan1080.setMouseOption1.

    Кадр строится с нуля (не read-modify-write): профиль, активный слот,
    количество и таблицы X / Y / RGB. Слоты — список словарей x, y, rgb.
    """
    if not 0 <= active <= 8:
        active = 0
    frame = bytearray(REPORT_LEN)
    frame[0] = CMD_SET_OPTION1
    frame[1] = profile & 0xFF
    frame[2] = active
    frame[3] = len(slots) & 0xFF

    for i, slot in enumerate(slots[:8]):
        x = int(slot.get("x", 0)) & 0xFFFF
        y = int(slot.get("y", 0)) & 0xFFFF
        frame[8 + 2 * i] = x & 0xFF
        frame[9 + 2 * i] = x >> 8
        frame[24 + 2 * i] = y & 0xFF
        frame[25 + 2 * i] = y >> 8
        rgb = int(slot.get("rgb_num", 0)) & 0xFFFFFF
        frame[40 + 3 * i] = (rgb >> 16) & 0xFF
        frame[41 + 3 * i] = (rgb >> 8) & 0xFF
        frame[42 + 3 * i] = rgb & 0xFF

    frame[7] = (0xFF - (sum(frame[0:7]) & 0xFF)) & 0xFF
    return bytes(frame)


def decode_option1(b):
    active = b[2] if b[2] <= 8 else 0
    count = b[3]
    slots = []
    for i in range(min(count, 8)):
        x = b[8 + 2 * i] | (b[9 + 2 * i] << 8)
        y = b[24 + 2 * i] | (b[25 + 2 * i] << 8)
        rgb = (b[40 + 3 * i] << 16) | (b[41 + 3 * i] << 8) | b[42 + 3 * i]
        slots.append({"index": i, "x": x, "y": y, "rgb": f"#{rgb:06x}"})
    return {"active_slot": active, "slot_count": count, "slots": slots}


def decode_buttons(b):
    names = ["левая", "правая", "средняя", "вперёд", "назад"]
    entries = []
    for i in range(16):
        chunk = b[4 * i : 4 * i + 4]
        if not any(chunk):
            continue
        entries.append(
            {
                "index": i,
                "name": names[i] if i < len(names) else f"кнопка {i + 1}",
                "raw": " ".join(f"{x:02x}" for x in chunk),
            }
        )
    return entries


# ---------------------------------------------------------------- модели

# id из ответа 0x8F -> характеристики (таблица моделей драйвера)
MODELS = {
    1893: {"name": "R2", "sensor": "PAW3950", "lod_mm": [0.7, 1.0, 2.0], "dpi_max": 42000},
    3009: {"name": "R2", "sensor": "PAW3950", "lod_mm": [0.7, 1.0, 2.0], "dpi_max": 42000},
    1643: {"name": "R3", "sensor": "PAW3395", "lod_mm": [1.0, 2.0], "dpi_max": 26000},
}


def read_model_id(dev):
    """Идентификатор модели из ответа 0x8F (байты 1..4, u32 LE)."""
    block = dev.read_block(CMD_GET_INFOR)
    if not block or block[0] != CMD_GET_INFOR:
        return None
    return struct.unpack("<I", bytes(block[1:5]))[0]


def model_info(model_id):
    """Описание модели или None, если идентификатор незнаком."""
    return MODELS.get(model_id)


def lod_steps(model_id):
    """Ступени высоты отрыва в мм для конкретной модели."""
    info = model_info(model_id)
    return info["lod_mm"] if info else [0.7, 1.0, 2.0]


# ---------------------------------------------------------------- команды


def _usages_line(dev):
    if dev.usage_pairs:
        shown = ", ".join(f"{up:04X}:{u:04X}" for up, u in dev.usage_pairs[:6])
        return shown + (" …" if len(dev.usage_pairs) > 6 else "")
    return "— (%s)" % (dev.desc_error or "дескриптор недоступен")


def cmd_detect(args):
    devices = scan()
    if not devices and not UNREADABLE:
        print("Не найдено ни одного /dev/hidraw*. Устройство подключено?")
        return 1

    if devices:
        print(f"Узлов hidraw (открыто): {len(devices)}\n")

    for d in devices:
        tag = classify(d)
        interesting = d.vid == VID_ATTACK_SHARK or bool(tag)
        if not interesting:
            continue
        print(f"{d.path}  {d.vid:04X}:{d.pid:04X}  {d.name or '—'}")
        if d.phys:
            print(f"    интерфейс: input{d.iface}  [{d.phys}]" if d.iface is not None
                  else f"    интерфейс: [{d.phys}]")
        print(f"    usages  : {_usages_line(d)}")
        print(f"    дескрипт: {d.desc_size or 0} Б" + (
            f", ioctl: {d.desc_error}" if d.desc_error and not d.desc_size else ""))
        if d.vid == VID_ATTACK_SHARK and d.desc_bytes:
            print(f"    hex     : {d.desc_bytes[:48].hex(' ')}")
        print(f"    вердикт : {tag or '—'}")
        print(f"    доступ  : {'ok' if os.access(d.path, os.R_OK | os.W_OK) else 'нет прав (udev)'}")

    if UNREADABLE:
        print()
        print(f"Узлов hidraw без прав на открытие: {len(UNREADABLE)}")
        for u in UNREADABLE:
            ids = f"{u['vid']:04X}:{u['pid']:04X}" if u["vid"] is not None else "????:????"
            hint = "   <-- ATTACK SHARK" if u["vid"] == VID_ATTACK_SHARK else ""
            print(f"{u['path']}  {ids}  {u['name'] or '—'}{hint}")
            print(f"    причина : {u['error']}")
        if any(u["vid"] == VID_ATTACK_SHARK for u in UNREADABLE):
            print()
            print("Мышь видна, но открыть узел без root нельзя. Один раз установите правило:")
            print("    sudo bash install.sh")
            print("    затем переподключите приёмник")
            print("Разово, без установки:")
            print("    sudo python3 r2ctl.py info")

    print()
    mice = find_mice(devices)
    print(f"Мышей в семействе PAN1080 (конфигурация): {len(mice)}")
    for d in mice:
        if is_config_iface(d):
            how = "по usage page FFFF / usage 0002"
        elif _has_vendor_usage(d):
            how = "по vendor-коллекции в дескрипторе"
        elif d.iface == CONFIG_IFACE_HINT:
            how = f"эвристика: интерфейс input{CONFIG_IFACE_HINT} (MI_02)"
        else:
            how = "эвристика: единственный узел ATTACK SHARK"
        print(f"  {d.path} — {how}")
    if not mice and any(d.vid == VID_ATTACK_SHARK for d in devices):
        print()
        print("ATTACK SHARK виден, но интерфейс конфигурации (usage page FFFF, usage 0002)")
        print("не распознан — смотрите usages выше. Временный обход:")
        print("    sudo python3 r2ctl.py info --path /dev/hidrawN")
    return 0


def cmd_info(args):
    dev = _open(args)
    try:
        out = {"device": {"path": dev.path, "vid": f"{dev.vid:04X}", "pid": f"{dev.pid:04X}"}}

        rev = dev.read_block(CMD_GET_REV)
        if rev:
            out["device"]["firmware"] = f"{(rev[2] << 8) | rev[1]:#06x}"
            out["device"]["revision_raw"] = rev[:8].hex(" ")

        info = dev.read_block(CMD_GET_INFOR)
        if info:
            out["device"]["info_raw"] = info[:8].hex(" ")
            model_id = struct.unpack("<I", bytes(info[1:5]))[0]
            out["device"]["model_id"] = model_id
            known = model_info(model_id)
            if known:
                out["device"]["model"] = known["name"]
                out["device"]["sensor"] = known["sensor"]
                out["device"]["lift_steps_mm"] = known["lod_mm"]
                out["device"]["dpi_max"] = known["dpi_max"]

        opt0 = dev.read_block(CMD_GET_OPTION0)
        if opt0:
            out["settings"] = decode_option0(opt0)
        else:
            out["settings"] = "нет ответа"

        opt1 = dev.read_block(CMD_GET_OPTION1)
        if opt1:
            out["dpi"] = decode_option1(opt1)
        else:
            out["dpi"] = "нет ответа"

        buttons = dev.read_block(CMD_GET_KEYMATRIX, expect_echo=False)
        if buttons:
            out["buttons"] = decode_buttons(buttons)

        print(json.dumps(out, indent=2, ensure_ascii=False))
    finally:
        dev.close()
    return 0


def _bool_arg(value):
    return str(value).lower() in ("1", "on", "true", "yes", "вкл", "да")


def cmd_set(args):
    dev = _open(args)
    try:
        block = dev.read_block(CMD_GET_OPTION0)
        if block is None:
            raise SystemExit("Устройство не ответило на чтение настроек — запись отменена.")

        new = bytearray(block)
        changed = []

        if args.polling is not None:
            if args.polling not in POLLING_CODES:
                raise SystemExit(f"Допустимо: {sorted(POLLING_CODES, reverse=True)} Гц")
            new[OFF_POLLING] = POLLING_CODES[args.polling]
            changed.append(f"polling={args.polling}Гц")
        if args.debounce is not None:
            if not 0 <= args.debounce <= 20:
                raise SystemExit("Антидребезг: 0..20 мс")
            new[OFF_DEBOUNCE] = args.debounce
            changed.append(f"debounce={args.debounce}мс")
        if args.lod is not None:
            steps = lod_steps(read_model_id(dev))
            if args.lod not in steps:
                allowed = ", ".join(f"{value:g}" for value in steps)
                raise SystemExit(f"Для этой модели высота отрыва: {allowed} мм")
            new[OFF_LIFT] = steps.index(args.lod)
        if args.angle_snap is not None:
            new[OFF_ANGLE] = 1 if _bool_arg(args.angle_snap) else 0
            changed.append(f"angle_snap={new[OFF_ANGLE]}")
        if args.motion_sync is not None:
            bits = new[OFF_FLAGS] | (new[OFF_FLAGS + 1] << 8)
            bits = bits | FLAG_SMOOTH if _bool_arg(args.motion_sync) else bits & ~FLAG_SMOOTH
            new[OFF_FLAGS] = bits & 0xFF
            new[OFF_FLAGS + 1] = (bits >> 8) & 0xFF
            changed.append(f"motion_sync={bool(bits & FLAG_SMOOTH)}")
        if args.light is not None:
            bits = new[OFF_FLAGS] | (new[OFF_FLAGS + 1] << 8)
            bits = bits | FLAG_LIGHT_ON if _bool_arg(args.light) else bits & ~FLAG_LIGHT_ON
            new[OFF_FLAGS] = bits & 0xFF
            new[OFF_FLAGS + 1] = (bits >> 8) & 0xFF
            changed.append(f"light={bool(bits & FLAG_LIGHT_ON)}")
        if args.x_sens is not None:
            if not 1 <= args.x_sens <= 255:
                raise SystemExit("Чувствительность X: 1..255")
            new[OFF_XSENS] = args.x_sens
            changed.append(f"x_sens={args.x_sens}")
        if args.y_sens is not None:
            if not 1 <= args.y_sens <= 255:
                raise SystemExit("Чувствительность Y: 1..255")
            new[OFF_YSENS] = args.y_sens
            changed.append(f"y_sens={args.y_sens}")
        if args.sleep_bt is not None:
            new[OFF_SLEEP + 0 : OFF_SLEEP + 2] = struct.pack("<H", args.sleep_bt & 0xFFFF)
            changed.append(f"sleep_bt={args.sleep_bt}с")
        if args.sleep_24 is not None:
            new[OFF_SLEEP + 4 : OFF_SLEEP + 6] = struct.pack("<H", args.sleep_24 & 0xFFFF)
            changed.append(f"sleep_24={args.sleep_24}с")

        if not changed:
            raise SystemExit("Нечего менять. Смотрите `r2ctl set --help`.")

        frame = option0_command(new)
        print("Изменения : " + ", ".join(changed))
        print("Кадр 0x53 : " + frame[:20].hex(" "))
        if args.dry_run:
            print("\n--dry-run: устройству ничего не отправлено.")
            return 0

        if not dev.write_frame(frame):
            raise SystemExit("Приёмник не дал отправить кадр 0x53.")
        time.sleep(0.25)

        check = dev.read_block(CMD_GET_OPTION0)
        if check is None:
            print("\nЗаписано, но прочитать обратно не удалось. Проверьте `r2ctl info`.")
            return 1
        got = decode_option0(check)
        print("\nПрочитано обратно:")
        for key in ("polling_hz", "debounce_ms", "lift_off", "angle_snap", "motion_sync", "light_on",
                    "x_sensitivity", "y_sensitivity"):
            print(f"  {key:15s}: {got[key]}")
        return 0
    finally:
        dev.close()


def cmd_dpi(args):
    dev = _open(args)
    try:
        block = dev.read_block(CMD_GET_OPTION1)
        if block is None:
            raise SystemExit("Устройство не ответило на чтение таблицы DPI.")

        info = decode_option1(block)
        active = args.active if args.active is not None else info["active_slot"]
        slots = [{"x": s["x"], "y": s["y"], "rgb_num": int(s["rgb"][1:], 16)}
                 for s in info["slots"]]

        if args.active is not None:
            if not 0 <= args.active <= 8:
                raise SystemExit("Активный слот: 0..8")
        if args.set_slot:
            slot, x, y = args.set_slot
            if not 1 <= slot <= 8:
                raise SystemExit("Слот DPI: 1..8")
            slots[slot - 1]["x"] = x
            slots[slot - 1]["y"] = y

        if args.active is not None or args.set_slot:
            frame = option1_command(block[1], active, slots)
            print("Кадр 0x54 : " + frame[:20].hex(" "))
            if args.dry_run:
                print("--dry-run: не отправлено.")
                return 0
            if not dev.write_frame(frame):
                raise SystemExit("Приёмник не дал отправить кадр 0x54.")
            block = dev.read_block(CMD_GET_OPTION1) or block
            info = decode_option1(block)

        if args.active is not None:
            if not 0 <= args.active <= 8:
                raise SystemExit("Активный слот: 0..8")
            new[2] = args.active
        if args.set_slot:
            slot, x, y = args.set_slot
            if not 1 <= slot <= 8:
                raise SystemExit("Слот DPI: 1..8")
            i = slot - 1
            new[8 + 2 * i : 10 + 2 * i] = struct.pack("<H", x & 0xFFFF)
            new[24 + 2 * i : 26 + 2 * i] = struct.pack("<H", y & 0xFFFF)

        if args.active is not None or args.set_slot:
            frame = frame_from_block(CMD_SET_OPTION1, new)
            print("Кадр 0x54 : " + frame[:20].hex(" "))
            if args.dry_run:
                print("--dry-run: не отправлено.")
                return 0
            dev.write_block(CMD_SET_OPTION1, new)
            time.sleep(0.25)
            block = dev.read_block(CMD_GET_OPTION1) or block
            info = decode_option1(block)

        if not args.quiet:
            print(f"Активный слот: {info['active_slot']}   слотов: {info['slot_count']}")
            for s in info["slots"]:
                mark = "*" if s["index"] == info["active_slot"] else " "
                print(f" {mark} {s['index'] + 1}: X={s['x']:>6}  Y={s['y']:>6}  LED={s['rgb']}")
            if args.raw:
                print("\nСырой блок 0xD4 (первые 32 байта):")
                print("  " + block[:32].hex(" "))
        return 0
    finally:
        dev.close()


def cmd_backup(args):
    """Сохранить блоки настроек в JSON."""
    dev = _open(args)
    try:
        blocks = {}
        for name, cmd, echo in (
            ("option0", CMD_GET_OPTION0, True),
            ("option1", CMD_GET_OPTION1, True),
            ("buttons", CMD_GET_KEYMATRIX, False),
        ):
            block = dev.read_block(cmd, expect_echo=echo)
            if block is None:
                print(f"! {name}: нет ответа")
                continue
            blocks[name] = base64.b64encode(block).decode()

        if "option0" not in blocks:
            raise SystemExit("Настройки прочитать не удалось — копия не сохранена.")

        payload = {
            "created": time.strftime("%Y-%m-%d %H:%M:%S"),
            "device": {"vid": f"{dev.vid:04X}", "pid": f"{dev.pid:04X}"},
            "blocks": blocks,
        }
        path = args.out or time.strftime("r2-backup-%Y%m%d-%H%M%S.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=False)
        print(f"Копия сохранена: {path}")
        return 0
    finally:
        dev.close()


def cmd_restore(args):
    """Применить сохранённую копию: блок настроек и таблицу DPI."""
    dev = _open(args)
    try:
        with open(args.source, encoding="utf-8") as fh:
            payload = json.load(fh)
        blocks = {k: base64.b64decode(v) for k, v in payload.get("blocks", {}).items()}
        if len(blocks.get("option0", b"")) < REPORT_LEN:
            raise SystemExit("В файле нет блока настроек.")

        ok = dev.write_frame(option0_command(blocks["option0"]))
        print(f"настройки : {'записано' if ok else 'не прошло'}")

        if len(blocks.get("option1", b"")) >= REPORT_LEN:
            info = decode_option1(blocks["option1"])
            slots = [
                {"x": s["x"], "y": s["y"], "rgb_num": int(s["rgb"][1:], 16)}
                for s in info["slots"]
            ]
            frame = option1_command(blocks["option1"][1], info["active_slot"], slots)
            ok1 = dev.write_frame(frame)
            print(f"DPI       : {'записано' if ok1 else 'не прошло'}")

        check = dev.read_block(CMD_GET_OPTION0)
        if check:
            got = decode_option0(check)
            print(f"прочитано : опрос={got['polling_hz']} Гц, "
                  f"антидребезг={got['debounce_ms']} мс, отрыв={got['lift_off']}")
        return 0
    finally:
        dev.close()


def cmd_buttons(args):
    dev = _open(args)
    try:
        block = dev.read_block(CMD_GET_KEYMATRIX, expect_echo=False)
        if block is None:
            raise SystemExit("Устройство не ответило на чтение матрицы кнопок.")
        print("Матрица (по 4 байта на действие):")
        for e in decode_buttons(block):
            print(f"  {e['name']:12s} [{e['index']:2d}]  {e['raw']}")
        return 0
    finally:
        dev.close()


def set_frame_verbatim(block, cmd=CMD_SET_OPTION0):
    """Кадр записи, побайтово повторяющий прочитанный блок.

    Отличие от «как прочитали» ровно одно и оно из штатного драйвера:
    байты 11=0x00, 17=0xFF, 18=0x08 он пишет константами при каждом сохранении
    (CommonMsPan1080.setMouseOption0). Всё остальное берётся из устройства как есть,
    поэтому такой кадр ничего не меняет по смыслу — им проверяется сам канал записи.
    """
    if len(block) < REPORT_LEN:
        raise ValueError("блок короче 64 байт")
    frame = bytearray(frame_from_block(cmd, block))
    frame[11] = 0x00
    frame[17] = 0xFF
    frame[18] = 0x08
    frame[7] = (0xFF - (sum(frame[0:7]) & 0xFF)) & 0xFF
    return bytes(frame)


def cmd_roundtrip(args):
    """Проверить канал ЗАПИСИ, не меняя ни одной настройки.

    Читаем блок 0xD3, отправляем его же кадром 0x53 и читаем снова.
    Если значения совпали — запись в мышь работает, и `set`/`restore`/GUI
    будут работать тоже. Скрипт ничего не «улучшает»: он пишет то же самое.
    """
    dev = _open(args)
    ok = True
    try:
        before = dev.read_block(CMD_GET_OPTION0)
        if before is None:
            print("Чтение 0xD3 не ответило — запись не проверена.")
            return 2

        frame = set_frame_verbatim(before)
        print(f"Прочитано   : {before[:20].hex(' ')}")
        print(f"Отправляем  : {frame[:20].hex(' ')}")
        print(f"Различия    : {diff_bytes(before, frame) or 'нет (только код команды и CRC)'}")

        if args.dry_run:
            print("\n--dry-run: устройству ничего не отправлено.")
            return 0

        if not dev.write_frame(frame):
            print("\nПриёмник не принял кадр 0x53 — запись недоступна (чтение при этом работает).")
            return 3
        time.sleep(SETTLE_AFTER_WRITE)

        after = None
        for _ in range(3):
            after = dev.read_block(CMD_GET_OPTION0)
            if after is not None:
                break
            time.sleep(CHECK_DELAY)
        if after is None:
            print("\nПосле записи чтение не ответило. Это уже важно: см. `r2ctl info`.")
            return 4

        if after == before:
            print("\nПосле записи: блок вернулся байт-в-байт — канал записи работает.")
        else:
            print(f"\nПосле записи отличаются байты: {diff_bytes(before, after)}")
            print("(если это 17/18 — так и должно быть: драйвер пишет туда константы)")

        got = decode_option0(after)
        want = decode_option0(before)
        keys = ("profile", "polling_hz", "debounce_ms", "light_on", "motion_sync",
                "x_sensitivity", "y_sensitivity", "lift_off", "angle_snap")
        print("\nНастройки до -> после:")
        for key in keys:
            mark = "ok" if got[key] == want[key] else "ИЗМЕНИЛОСЬ"
            print(f"  {key:15s}: {want[key]!r} -> {got[key]!r}   {mark}")
            if got[key] != want[key]:
                ok = False
        print("\nГотово: ни одна настройка не должна была измениться.")
        return 0 if ok else 5
    finally:
        dev.close()


def diff_bytes(a, b):
    """Список 'i:a->b' для отличающихся байт (для отчёта)."""
    if a is None or b is None:
        return "нет данных"
    out = []
    for i in range(min(len(a), len(b), REPORT_LEN)):
        if a[i] != b[i]:
            out.append(f"[{i}] {a[i]:02X}->{b[i]:02X}")
    return ", ".join(out)


def cmd_selftest(args):
    """Проверка сборки кадров без устройства."""
    vectors = [
        ((0x80, b""), "80 00 00 00 00 00 00 7f"),
        ((0xD3, b""), "d3 00 00 00 00 00 00 2c"),
        ((0xD4, b""), "d4 00 00 00 00 00 00 2b"),
        ((0xD0, b""), "d0 00 00 00 00 00 00 2f"),
        ((0x53, b""), "53 00 00 00 00 00 00 ac"),
        ((0x54, b""), "54 00 00 00 00 00 00 ab"),
        ((0xF7, b""), "f7 00 00 00 00 00 00 08"),
        ((0xFC, b""), "fc 00 00 00 00 00 00 03"),
    ]
    failures = 0
    for (cmd, params), expected in vectors:
        frame = make_frame(cmd, params)
        got = frame[:8].hex(" ")
        if got != expected or not checksum_ok(frame) or len(frame) != REPORT_LEN:
            failures += 1
            print(f"FAIL 0x{cmd:02X}: got='{got}' expected='{expected}'")
    print(f"Векторы: {len(vectors) - failures}/{len(vectors)} совпали.")
    return 0 if failures == 0 else 1


# ---------------------------------------------------------------- main


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="r2ctl.py",
        description="Настройка ATTACK SHARK R2/R3 (PAN1080, 3151:402D) на Linux.",
    )
    parser.add_argument("--path", help="путь /dev/hidrawN (иначе — автопоиск)")
    parser.add_argument("--index", type=int, help="какая мышь, если подключено несколько (0,1,...)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("detect", help="показать hidraw-устройства и вердикт")
    sub.add_parser("selftest", help="проверить сборку кадров без устройства")
    sub.add_parser("info", help="прочитать все настройки мыши")
    sub.add_parser("buttons", help="показать матрицу кнопок")

    p_set = sub.add_parser("set", help="записать настройки (read-modify-write)")
    p_set.add_argument("--polling", type=int, help="125/250/500/1000/2000/4000/8000 Гц")
    p_set.add_argument("--debounce", type=int, help="антидребезг, мс (0..20)")
    p_set.add_argument("--lod", type=float, help="высота отрыва: 0.7 / 1.0 / 2.0 мм")
    p_set.add_argument("--angle-snap", help="on/off")
    p_set.add_argument("--motion-sync", help="on/off (флаг smooth)")
    p_set.add_argument("--light", help="подсветка on/off")
    p_set.add_argument("--x-sens", type=int, help="чувствительность X, %% (1..255)")
    p_set.add_argument("--y-sens", type=int, help="чувствительность Y, %% (1..255)")
    p_set.add_argument("--sleep-bt", type=int, help="сон Bluetooth, секунды")
    p_set.add_argument("--sleep-24", type=int, help="сон 2.4G, секунды")
    p_set.add_argument("--dry-run", action="store_true", help="только показать кадр")

    p_dpi = sub.add_parser("dpi", help="таблица DPI")
    p_dpi.add_argument("--active", type=int, help="активный слот (0..8)")
    p_dpi.add_argument("--set-slot", nargs=3, type=int, metavar=("N", "X", "Y"),
                       help="слот N (1..8) и значения X, Y")
    p_dpi.add_argument("--quiet", action="store_true")
    p_dpi.add_argument("--raw", action="store_true", help="показать сырые байты блока")
    p_dpi.add_argument("--dry-run", action="store_true")

    p_rt = sub.add_parser("roundtrip",
                          help="проверить запись, записав обратно то же самое")
    p_rt.add_argument("--dry-run", action="store_true", help="только показать кадр")

    p_backup = sub.add_parser("backup", help="сохранить настройки в JSON")
    p_backup.add_argument("--out", help="имя файла (по умолчанию с меткой времени)")

    p_restore = sub.add_parser("restore", help="применить сохранённую копию")
    p_restore.add_argument("source", metavar="ФАЙЛ", help="JSON, созданный backup")

    args = parser.parse_args(argv)

    handlers = {
        "detect": cmd_detect,
        "selftest": cmd_selftest,
        "info": cmd_info,
        "set": cmd_set,
        "roundtrip": cmd_roundtrip,
        "dpi": cmd_dpi,
        "backup": cmd_backup,
        "restore": cmd_restore,
        "buttons": cmd_buttons,
    }
    return handlers[args.command](args)


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
