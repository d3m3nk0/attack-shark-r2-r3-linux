[Русский](README.md) · **English**

![ATTACK SHARK R2/R3 on Linux](r2-linux/docs/screenshots/gui-home.png)

# R2 / R3 on Linux

**Configure Attack Shark R2 / R3 mice and the Redragon K552RGB-1 keyboard
on Linux Mint.** No Wine, no cloud, no root after installation — and a cat.

![Linux](https://img.shields.io/badge/Linux-Mint%2022-87CF3E?logo=linux&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Tk](https://img.shields.io/badge/GUI-Tk-FF7F50)
![License](https://img.shields.io/badge/license-MIT-blue)
![Status](https://img.shields.io/badge/status-beta-orange)

The mouse protocol was reconstructed from the stock Windows driver and
**verified on real hardware**, writes included: polling rate, debounce, lift-off
distance and the DPI table — every write read back and the original values
restored.

---

## Features

| | |
|---|---|
| 🖱 **Settings** | polling rate, debounce, lift-off distance, motion sync, angle snapping, X/Y sensitivity, lighting |
| 🎯 **DPI** | six stages: X, Y, LED colour and level bar; R2 goes up to 42 000, R3 has its own table |
| 🎛 **Buttons** | the matrix exactly as the mouse reports it |
| 🌙 **Themes** | dark and light, one click to switch |
| 🌍 **Languages** | Russian and English UI |
| 📎 **Shortcuts** | appear in the menu and on the desktop on first launch |
| 🛠 **CLI** | `r2ctl` — the same from a terminal: `detect`, `info`, `dpi`, `backup`, `restore`, `roundtrip` |
| ⌨️ **Keyboard** | Redragon K552RGB-1 detected automatically; the settings tab is planned |

Every write is verified by reading back. Factory reset and firmware update are
**deliberately not implemented** — to avoid bricking the mouse.

---

## Screenshots

![Settings](r2-linux/docs/screenshots/gui-settings.png)

![DPI](r2-linux/docs/screenshots/gui-dpi.png)

![Light theme](r2-linux/docs/screenshots/gui-home-light.png)

---

## Quick start

```bash
git clone https://github.com/d3m3nk0/attack-shark-r2-r3-linux
cd attack-shark-r2-r3-linux/r2-linux

bash check.sh                 # what is visible and readable, changes nothing
sudo bash install.sh          # r2ctl + r2gui + udev rule
# reconnect the mouse receiver once

r2gui                         # GUI configurator
r2ctl info                    # everything in the terminal
```

No install and no mouse — the window on recorded sample data:

```bash
python3 r2gui.py --demo
```

Only Python 3 and Tk are needed (`sudo apt install python3-tk`).

If hidraw is root-only, the window does not panic: a strip appears on top with
**“Grant access”**, which installs the udev rule via `pkexec` and re-reads the
mouse.

---

## The hardware

| | |
|---|---|
| VID:PID | `3151:402D`, **PAN1080** family, interface `MI_02` |
| Model | R2 (`id 1893`) — PAW3950; R3 (`id 1643`) — PAW3395 |
| Keyboard | Redragon K552RGB-1, `0C45:5104` |
| Protocol | 65-byte feature report, `0xF7/0xF6/0xFC` state machine |

Full write-up: [`r2-linux/docs/pan1080-protocol.md`](r2-linux/docs/pan1080-protocol.md)
(in Russian, marked “verified / unverified”).

---

## Documentation

- [`r2-linux/README.md`](r2-linux/README.md) — full guide: install, GUI, CLI, keyboard, diagnostics (Russian);
- [`r2-linux/КАК-ЗАПУСТИТЬ.md`](r2-linux/КАК-ЗАПУСТИТЬ.md) — step by step for the first launch (Russian);
- [`r2-linux/docs/DEVLOG.md`](r2-linux/docs/DEVLOG.md) — how the project was built and how to continue (Russian);
- [`r2-linux/docs/PLAN.md`](r2-linux/docs/PLAN.md) — what is next, keyboard settings first (Russian);
- [`r2-linux/docs/pan1080-protocol.md`](r2-linux/docs/pan1080-protocol.md) — the protocol.

---

## Layout

```
r2-linux/        the program itself: r2ctl, r2gui, themes, i18n, shortcuts, udev
  docs/          protocol, dev log, plan, screenshots
_tools/          cat, icon, docs screenshots, tests
AGENTS.md        notes for a new development session
```

---

## Development

The project is alive: history and rules in [DEVLOG](r2-linux/docs/DEVLOG.md),
tasks in [PLAN](r2-linux/docs/PLAN.md). Next up:

1. **Keyboard** tab — lighting through `rgb_keyboard`, then a native HID driver;
2. key remapping and macros (evdev/uinput);
3. mouse profiles and lighting verified on real hardware.

Tests without hardware (Windows, demo mode):

```bash
python _tools/test_gui.py
python _tools/test_shortcut.py
python _tools/test_devices.py
```

---

## License

MIT — see [LICENSE](LICENSE). Not affiliated with the manufacturer; everything is
based on reverse engineering. Use at your own risk.

Third-party projects: [kz-control-linux](https://github.com/kz0/kz-control-linux) (MIT),
[rgb_keyboard](https://github.com/dokutan/rgb_keyboard) (GPL-3),
[rgb-keyboard-studio](https://github.com/fedecarpi/rgb-keyboard-studio) (GPL-3).
