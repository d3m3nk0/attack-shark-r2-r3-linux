"""Проверка распознавания клавиатуры на поддельном sysfs (без Linux)."""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "r2-linux"))

import r2devices  # noqa: E402


def write_uevent(base, name, hid_id):
    folder = os.path.join(base, name, "device")
    os.makedirs(folder)
    with open(os.path.join(folder, "uevent"), "w", encoding="utf-8") as fh:
        fh.write("DRIVER=hid-generic\n")
        if hid_id:
            fh.write("HID_ID=%s\n" % hid_id)
        fh.write("HID_NAME=%s\n" % name)
        fh.write("HID_PHYS=usb-0000:00:14.0-3/input0\n")


base = tempfile.mkdtemp(prefix="r2dev-")
write_uevent(base, "event0", "0003:000004D9:0000A09F")
write_uevent(base, "event1", "0003:00003151:0000402D")
write_uevent(base, "event2", "0003:000004D9:0000A09F")
write_uevent(base, "event3", None)

# перезапишем имена: event0 — наша клавиатура, event1 — приёмник мыши,
# event2 — обычная клавиатура ноутбука, event3 — без HID (пропуск)
for folder, name in (("event0", "Redragon K552RGB-1 Keyboard"),
                     ("event1", "2.4G Wireless Mouse"),
                     ("event2", "AT Translated Set 2 keyboard")):
    path = os.path.join(base, folder, "device", "uevent")
    text = open(path, encoding="utf-8").read()
    text = text.replace("HID_NAME=event0", "HID_NAME=" + name) \
               .replace("HID_NAME=event1", "HID_NAME=" + name) \
               .replace("HID_NAME=event2", "HID_NAME=" + name)
    open(path, "w", encoding="utf-8").write(text)

# event1 должен нести VID мыши 3151:402D
path = os.path.join(base, "event1", "device", "uevent")
text = open(path, encoding="utf-8").read().replace(
    "HID_ID=0003:00003151:0000402D", "HID_ID=0003:00003151:0000402D")
open(path, "w", encoding="utf-8").write(text)

# ещё одна «наша» клавиатура, но её коллекция — consumer control
write_uevent(base, "event4", "0003:000004D9:0000A09F")
path = os.path.join(base, "event4", "device", "uevent")
text = open(path, encoding="utf-8").read().replace(
    "HID_NAME=event4", "HID_NAME=Redragon K552RGB-1 Consumer Control")
open(path, "w", encoding="utf-8").write(text)

items = r2devices._linux_event_keyboards(base)
names = [item["name"] for item in items]

assert "Redragon K552RGB-1 Keyboard" in names, names
assert "AT Translated Set 2 keyboard" in names, names
assert "2.4G Wireless Mouse" not in names, "приёмник мыши попал в клавиатуры"
assert all("Consumer" not in name for name in names), names
assert items[0]["hint"] and items[0]["name"].startswith("Redragon"), names
assert items[0]["vid"] == 0x04D9 and items[0]["pid"] == 0xA09F, items[0]

primary = r2devices.primary_keyboard(items)
assert primary["name"] == "Redragon K552RGB-1 Keyboard", primary
assert "04D9:A09F" in r2devices.label(primary)

# hidraw-путь: только «свои» имена
hbase = tempfile.mkdtemp(prefix="r2hid-")
write_uevent(hbase, "hidraw0", None)
open(os.path.join(hbase, "hidraw0", "device", "uevent"), "w").write(
    "HID_NAME=Redragon K552RGB-1 Keyboard\n")
write_uevent(hbase, "hidraw1", None)
open(os.path.join(hbase, "hidraw1", "device", "uevent"), "w").write(
    "HID_NAME=Logitech USB Receiver\n")
raw = r2devices._linux_hidraw_keyboards(hbase)
assert len(raw) == 1 and raw[0]["name"].startswith("Redragon"), raw

# --- живой случай с Mint: клавиатура называет себя «SONiX USB DEVICE» ---
# дескриптор: Usage Page Generic Desktop, Usage Keyboard
KEYBOARD_DESC = bytes.fromhex("05010906a101050719e029e715002501750195088102"
                              "950175088101050819012905910295017503"
                              "9103950675081581257f0507190029ff8100c0")
MOUSE_DESC = bytes.fromhex("05010902a1010901a10005091901290515002501"
                           "95017505810295038101050116018026ff7f0930"
                           "0931751095028106")

kbase = tempfile.mkdtemp(prefix="r2kbd-")
ibase = tempfile.mkdtemp(prefix="r2inp-")


def write_node(base, node, hid_id, hid_name, phys, descriptor=None):
    folder = os.path.join(base, node, "device")
    os.makedirs(folder, exist_ok=True)
    open(os.path.join(folder, "uevent"), "w", encoding="utf-8").write(
        "HID_ID=%s\nHID_NAME=%s\nHID_PHYS=%s\n" % (hid_id, hid_name, phys))
    if descriptor is not None:
        open(os.path.join(folder, "report_descriptor"), "wb").write(descriptor)


def write_input(base, node, phys, name):
    folder = os.path.join(base, node, "device")
    os.makedirs(folder, exist_ok=True)
    open(os.path.join(folder, "uevent"), "w", encoding="utf-8").write(
        "HID_PHYS=%s\n" % phys)
    open(os.path.join(folder, "name"), "w", encoding="utf-8").write(name + "\n")


KBD_PHYS = "usb-0000:00:1a.0-1.4/input0"
MOUSE_PHYS = "usb-0000:00:1d.0-1.6/input2"
write_node(kbase, "hidraw0", "0003:00000C45:00005004", "SONiX USB DEVICE",
           KBD_PHYS, KEYBOARD_DESC)
write_node(kbase, "hidraw1", "0003:00000C45:00005004", "SONiX USB DEVICE",
           "usb-0000:00:1a.0-1.4/input1", KEYBOARD_DESC)
write_node(kbase, "hidraw2", "0003:00003151:0000402D", "2.4G Wireless Mouse",
           MOUSE_PHYS, MOUSE_DESC)
write_input(ibase, "event0", KBD_PHYS, "SONiX USB DEVICE")
write_input(ibase, "event2", MOUSE_PHYS, "2.4G Wireless Mouse")

mint = r2devices._linux_hidraw_keyboards(kbase, ibase)
names = [item["name"] for item in mint]
assert len(mint) == 2, mint
assert all(name.startswith("Redragon K552RGB-1") for name in names), names
assert all(item["vid"] == 0x0C45 and item["pid"] == 0x5004 for item in mint), mint
assert not any("Mouse" in name for name in names), names

print("ok: найдено", names)
print("ok: hidraw", [item["name"] for item in raw])
print("ok: SONiX-клавиатура опознана по дескриптору", names)
print("PASS")
