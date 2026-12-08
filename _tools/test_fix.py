# -*- coding: utf-8 -*-
"""Проверка разбора hidraw-данных без устройства (только чистая логика)."""
import struct
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "r2-linux"))
import r2ctl  # noqa: E402

fails = []


def check(name, got, want):
    ok = got == want
    print(("  ok   " if ok else "  FAIL ") + name + f": {got!r}" + ("" if ok else f" (ждали {want!r})"))
    if not ok:
        fails.append(name)


print("1. hidraw_devinfo: bustype/vendor/product")
raw = struct.pack("<Ihh", 3, 0x3151, 0x4026)
b, v, p = struct.unpack("<Ihh", raw)
check("vid", v & 0xFFFF, 0x3151)
check("pid", p & 0xFFFF, 0x4026)
check("bustype", b, 3)

print("2. старый разбор (было) видел бы мусор")
old_vid, old_pid = struct.unpack("<HH", raw[:4])
print(f"  было vid={old_vid:04X} pid={old_pid:04X} — поэтому узлы отфильтровывались")

print("3. номер ioctl дескриптора")
check("HIDIOCGRDESC", r2ctl.HIDIOCGRDESC, 0x90044802)
check("размер в номере", (r2ctl.HIDIOCGRDESC >> 16) & 0x3FFF, 4100)
check("HIDIOCGRDESCSIZE", r2ctl.HIDIOCGRDESCSIZE, 0x80044801)
check("HIDIOCGRAWINFO", r2ctl.HIDIOCGRAWINFO, 0x80084803)

print("4. дескриптор: page FFFF / usage 0002 обычным usage")


def usage(page, uid):
    if page > 0xFFFF or uid > 0xFFFF:
        raise ValueError
    if page <= 0xFF and uid <= 0xFF:
        return bytes([0x06, page, 0x09, uid])
    if uid <= 0xFF:
        return bytes([0x06, page & 0xFF, page >> 8, 0x09, uid])
    return bytes([0x06, page & 0xFF, page >> 8, 0x09, uid & 0xFF, uid >> 8])


d = usage(0xFFFF, 0x0002) + b"\xa1\x01" + b"\xc0"
check("pairs обычный usage", r2ctl.parse_report_descriptor(d), [(0xFFFF, 0x0002)])

print("5. дескриптор: расширенный usage (4 байта, page+id)")


def vendor_usage_ext(page, uid):
    # 0x0b = Usage (4 байта): 32-битное значение = page << 16 | id, little-endian
    value = (page << 16) | uid
    return bytes([0x0B]) + value.to_bytes(4, "little")


d2 = vendor_usage_ext(0xFF02, 0x0002) + b"\xa1\x01\xc0"
check("pairs расширенный usage", r2ctl.parse_report_descriptor(d2), [(0xFF02, 0x0002)])

print("6. детект по паре FFFF:0002")


class Fake(r2ctl.HidrawDevice):
    def __init__(self, path, vid, pid, pairs, desc_size=64, err="", phys="", desc=b""):
        super().__init__(path)
        self.vid, self.pid = vid, pid
        self.usage_pairs = pairs
        self.desc_size = desc_size
        self.desc_error = err
        self.phys = phys
        self.desc_bytes = desc


mouse_cfg = Fake("/dev/hidraw9", 0x3151, 0x4026, [(0xFFFF, 0x0002)])
mouse_mouse = Fake("/dev/hidraw8", 0x3151, 0x4026, [(0x0001, 0x0002), (0x0001, 0x0030)])
kbd = Fake("/dev/hidraw0", 0x0C45, 0x5004, [(0x0001, 0x0006)])
check("find_mice нашёл конфиг", [m.path for m in r2ctl.find_mice([kbd, mouse_mouse, mouse_cfg])],
      ["/dev/hidraw9"])
check("is_config_iface мыши (не конфиг)", r2ctl.is_config_iface(mouse_mouse), False)
check("is_config_iface клавиатуры", r2ctl.is_config_iface(kbd), False)
check("usages_line пустой", r2ctl._usages_line(Fake("/dev/hidraw7", 0x3151, 0x4026, [], 0, "ENOTTY")),
      "— (ENOTTY)")

print("7. резервный поиск по vendor-коллекции")
other = Fake("/dev/hidraw6", 0x3151, 0x4026, [(0x0001, 0x0002), (0xFF01, 0x0001)])
check("строгая проверка не срабатывает", r2ctl.is_config_iface(other), False)
check("резервный нашёл", [m.path for m in r2ctl.find_mice([kbd, other])], ["/dev/hidraw6"])
check("строгий приоритетнее", [m.path for m in r2ctl.find_mice([other, mouse_cfg])], ["/dev/hidraw9"])
check("чужая мышь не берётся",
      [m.path for m in r2ctl.find_mice([Fake("/dev/hidraw5", 0x3151, 0x503D, [(0xFF01, 1)])])], [])

print("8. HID_PHYS -> номер интерфейса")
check("input2", r2ctl.iface_index("usb-0000:00:1d.0-1.6/input2"), 2)
check("input0", r2ctl.iface_index("usb-0000:00:1d.0-1.6/input0"), 0)
check("пусто", r2ctl.iface_index(""), None)
check("без input", r2ctl.iface_index("usb-foo"), None)

print("9. резерв по MI_02, когда usages не разобраны")
h2 = Fake("/dev/hidraw2", 0x3151, 0x402D, [], 71, "usages не разобраны",
          "usb-0000:00:1d.0-1.6/input0")
h3 = Fake("/dev/hidraw3", 0x3151, 0x402D, [], 120, "usages не разобраны",
          "usb-0000:00:1d.0-1.6/input1")
h4 = Fake("/dev/hidraw4", 0x3151, 0x402D, [], 20, "usages не разобраны",
          "usb-0000:00:1d.0-1.6/input2")
check("выбран input2", [m.path for m in r2ctl.find_mice([h2, h3, h4])], ["/dev/hidraw4"])
check("единственный узел", [m.path for m in r2ctl.find_mice([h4])], ["/dev/hidraw4"])
check("без подсказки — пусто", r2ctl.find_mice([h2, h3]), [])

print("10. HIDIOCGRDESC: поведение ядра при незаданном size")


class Kernel:
    """Повторяет драйвер hidraw.c: GRDESC копирует min(size, bLength) байт.

    Если size в структуре не выставлен (0) — ошибки нет, но копируется 0 байт.
    Именно так приходили нули: ioctl «успешен», дескриптор пустой.
    """
    def __init__(self, descriptor):
        self.descriptor = descriptor
        self.saw_size = []

    def ioctl(self, fd, cmd, buf):
        if cmd == r2ctl.HIDIOCGRDESCSIZE:
            buf[:] = struct.pack("<I", len(self.descriptor))
            return buf
        if cmd in (r2ctl.HIDIOCGRDESC, r2ctl.HIDIOCGRDESC_ALT):
            want = struct.unpack_from("<I", buf, 0)[0]
            self.saw_size.append(want)
            if want == 0:
                return buf
            n = min(want, len(self.descriptor))
            if n > (r2ctl.HID_MAX_DESCRIPTOR_SIZE - 1):
                return buf
            buf[4 : 4 + n] = self.descriptor[:n]
            return buf
        raise OSError(25, "ENOTTY")


desc = bytes([0x05, 0x01, 0x09, 0x02, 0xA1, 0x01, 0xC0])
real_fcntl = r2ctl.fcntl
try:
    r2ctl.fcntl = Kernel(desc)
    dev = Fake("/dev/hidraw4", 0x3151, 0x402D, [], len(desc))
    check("размер до вызова", dev.desc_size, len(desc))
    check("дескриптор получен", dev._descriptor_via_ioctl(3), desc)
    check("size выставлен заранее", r2ctl.fcntl.saw_size, [r2ctl.HID_MAX_DESCRIPTOR_SIZE - 1])

    # как было раньше: size не выставлялся -> ядро отдаёт нули
    old = bytearray(4 + r2ctl.HID_MAX_DESCRIPTOR_SIZE)
    r2ctl.fcntl.ioctl(3, r2ctl.HIDIOCGRDESC, old)
    check("без size — нули (старое поведение)", any(old[4:]), False)

    # мусор вместо дескриптора не принимается
    r2ctl.fcntl = Kernel(b"\x00" * 8)
    check("нулевой дескриптор отвергнут", Fake("/dev/hidraw4", 0x3151, 0x402D, [], 8)
          ._descriptor_via_ioctl(3), b"")

    # нет sysfs-файла -> пустая строка, без исключения
    r2ctl.fcntl = Kernel(desc)
    check("sysfs-фолбэк молчит без файла", Fake("/dev/hidraw4", 0x3151, 0x402D, [], 7)
          ._descriptor_via_sysfs(), b"")
finally:
    r2ctl.fcntl = real_fcntl

print("11. кадр записи «то же самое» (roundtrip)")
block = bytearray(r2ctl.REPORT_LEN)
block[0] = r2ctl.CMD_GET_OPTION0
block[r2ctl.OFF_POLLING] = 0x01          # 1000 Гц
block[r2ctl.OFF_DEBOUNCE] = 7
block[r2ctl.OFF_XSENS] = 100
block[r2ctl.OFF_YSENS] = 100
block[17] = 0x00
block[18] = 0x00
block[7] = (0xFF - (sum(block[0:7]) & 0xFF)) & 0xFF
block = bytes(block)

frame = r2ctl.set_frame_verbatim(block)
check("команда записи", frame[0], r2ctl.CMD_SET_OPTION0)
check("длина", len(frame), r2ctl.REPORT_LEN)
check("CRC верна", r2ctl.checksum_ok(frame), True)
check("11 = 0", frame[11], 0x00)
check("17 = FF", frame[17], 0xFF)
check("18 = 08", frame[18], 0x08)
check("остальное как в блоке", [i for i in range(8, 64) if i not in (17, 18) and frame[i] != block[i]], [])
check("смысл не изменился", r2ctl.decode_option0(frame), r2ctl.decode_option0(block))
check("различия только 0, 7, 17, 18", r2ctl.diff_bytes(block, frame),
      "[0] D3->53, [7] 2C->AC, [17] 00->FF, [18] 00->08")
same = bytearray(block)
same[7] = (0xFF - (sum(same[0:7]) & 0xFF)) & 0xFF
check("одинаковые блоки не дают различий", r2ctl.diff_bytes(block, bytes(same)), "")
try:
    r2ctl.set_frame_verbatim(b"\x00" * 10)
    check("короткий блок -> ValueError", "нет исключения", "ValueError")
except ValueError:
    check("короткий блок -> ValueError", "ValueError", "ValueError")

print()
if fails:
    print("ПРОВАЛЫ:", ", ".join(fails))
    sys.exit(1)
print("все проверки пройдены")
