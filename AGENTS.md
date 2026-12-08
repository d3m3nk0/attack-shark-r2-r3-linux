# Проект r2-linux — памятка для новой сессии

Эта папка — рабочая копия проекта «ATTACK SHARK R2/R3 и Redragon K552RGB-1
на Linux» (Python 3 + Tk, мышь PAN1080 `3151:402D`). Итоговые файлы
копируются на шару `\\192.168.1.12\Obmen-linux\r2` (папки `r2-linux` и
`_tools`).

Репозиторий: <https://github.com/d3m3nk0/attack-shark-r2-r3-linux> (ветка
`main`, тег `v0.1.0`). README русский — `README.md`, английский —
`README.en.md`.

Перед работой прочитайте:

1. `r2-linux/docs/DEVLOG.md` — как всё началось, что уже сделано, как
   устроено, какие правила уже оплачены ошибками;
2. `r2-linux/docs/PLAN.md` — что делать дальше; ближайший этап — настройки
   клавиатуры (A1: вкладка «Клавиатура» и `rgb_keyboard --detect`).

Быстрые факты:

- протокол мыши — `r2-linux/docs/pan1080-protocol.md`;
- тесты (Windows, без железа): `python _tools/test_gui.py`,
  `python _tools/test_shortcut.py`, `python _tools/test_devices.py`;
- любая запись в устройство — только с чтением обратно;
- после правок: тесты, окно `--demo` в обеих темах и на обоих языках,
  синхронизация изменённых файлов на шару (без `__pycache__` и временных
  отчётов).
