**Русский** · [English](README.en.md)

![ATTACK SHARK R2/R3 на Linux](r2-linux/docs/screenshots/gui-home.png)

# R2 / R3 на Linux

**Настройка мышей Attack Shark R2 / R3 и клавиатуры Redragon K552RGB-1
на Linux Mint.** Без Wine, без облака, без root после установки — и с котом.

![Linux](https://img.shields.io/badge/Linux-Mint%2022-87CF3E?logo=linux&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Tk](https://img.shields.io/badge/GUI-Tk-FF7F50)
![License](https://img.shields.io/badge/license-MIT-blue)
![Status](https://img.shields.io/badge/status-beta-orange)

Протокол мыши восстановлен из штатного драйвера Windows и **проверен на живой
мыши**, включая запись: частота опроса, антидребезг, высота отрыва, таблица
DPI — всё с чтением обратно и возвратом исходных значений.

---

## Что умеет

| | |
|---|---|
| 🖱 **Настройки** | частота опроса, антидребезг, высота отрыва, прямая коррекция, сглаживание, чувствительность X/Y, подсветка |
| 🎯 **DPI** | шесть ступеней: X, Y, цвет LED и полоска уровня; у R2 — до 42 000, у R3 — своя таблица |
| 🎛 **Кнопки** | матрица в том виде, в каком её отдаёт мышь |
| 🌙 **Темы** | тёмная и светлая, переключаются в один клик |
| 🌍 **Языки** | русский и английский интерфейс |
| 📎 **Ярлыки** | сами появляются в меню и на рабочем столе при первом запуске |
| 🛠 **CLI** | `r2ctl` — всё то же из терминала: `detect`, `info`, `dpi`, `backup`, `restore`, `roundtrip` |
| ⌨️ **Клавиатура** | Redragon K552RGB-1 опознаётся автоматически; вкладка настроек — в планах |

Любая запись проверяется чтением обратно. Команда сброса к заводским и
обновление прошивки **не реализованы намеренно** — чтобы не окирпичить мышь.

---

## Скриншоты

![Настройки](r2-linux/docs/screenshots/gui-settings.png)

![DPI](r2-linux/docs/screenshots/gui-dpi.png)

![Светлая тема](r2-linux/docs/screenshots/gui-home-light.png)

---

## Быстрый старт

```bash
git clone https://github.com/d3m3nk0/attack-shark-r2-r3-linux
cd attack-shark-r2-r3-linux/r2-linux

bash check.sh                 # что видно и читается, ничего не меняет
sudo bash install.sh          # r2ctl + r2gui + udev-правило
# переподключить приёмник мыши один раз

r2gui                         # графический конфигуратор
r2ctl info                    # все настройки в терминале
```

Без установки и без мыши — окно на записанном образце:

```bash
python3 r2gui.py --demo
```

Нужен только Python 3 и Tk (`sudo apt install python3-tk`).

Если hidraw закрыт без root, окно не падает: сверху появляется полоса
**«Дать доступ»**, которая ставит правило через `pkexec` и перечитывает мышь.

---

## Что это за железо

| | |
|---|---|
| VID:PID | `3151:402D`, семейство **PAN1080**, интерфейс `MI_02` |
| Модель | R2 (`id 1893`) — PAW3950; R3 (`id 1643`) — PAW3395 |
| Клавиатура | Redragon K552RGB-1, `0C45:5104` |
| Протокол | 65-байтовый feature report, кадры `0xF7/0xF6/0xFC` |

Подробный разбор: [`r2-linux/docs/pan1080-protocol.md`](r2-linux/docs/pan1080-protocol.md).

---

## Документация

- [`r2-linux/README.md`](r2-linux/README.md) — полное руководство: установка, окно, CLI, клавиатура, диагностика;
- [`r2-linux/КАК-ЗАПУСТИТЬ.md`](r2-linux/КАК-ЗАПУСТИТЬ.md) — пошагово для первого запуска;
- [`r2-linux/docs/DEVLOG.md`](r2-linux/docs/DEVLOG.md) — как проект делался и как его продолжать;
- [`r2-linux/docs/PLAN.md`](r2-linux/docs/PLAN.md) — что дальше (первым — вкладка «Клавиатура»);
- [`r2-linux/docs/pan1080-protocol.md`](r2-linux/docs/pan1080-protocol.md) — протокол с пометками «проверено / не проверено».

---

## Структура

```
r2-linux/        сама программа: r2ctl, r2gui, темы, i18n, ярлыки, udev
  docs/          протокол, лог разработки, план, скриншоты
_tools/          кот, иконка, снимки для документации, тесты
AGENTS.md        памятка для новой сессии разработки
```

---

## Разработка

Проект живой: история и правила — в [DEVLOG](r2-linux/docs/DEVLOG.md), задачи —
в [PLAN](r2-linux/docs/PLAN.md). Ближайшее:

1. вкладка **«Клавиатура»** — подсветка через `rgb_keyboard`, затем свой HID-драйвер;
2. переназначение клавиш и макросы (evdev/uinput);
3. профили мыши и проверка подсветки на железе.

Тесты без железа (Windows, демо-режим):

```bash
python _tools/test_gui.py
python _tools/test_shortcut.py
python _tools/test_devices.py
```

---

## Лицензия

MIT — см. [LICENSE](LICENSE). Проект не связан с производителем, всё основано
на реверс-инжиниринге; используйте на свой риск.

Сторонние проекты: [kz-control-linux](https://github.com/kz0/kz-control-linux) (MIT),
[rgb_keyboard](https://github.com/dokutan/rgb_keyboard) (GPL-3),
[rgb-keyboard-studio](https://github.com/fedecarpi/rgb-keyboard-studio) (GPL-3).
