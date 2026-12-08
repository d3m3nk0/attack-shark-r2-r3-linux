#!/usr/bin/env bash
# desktop.sh — ярлык с котом: меню приложений и рабочий стол.
#
#   bash desktop.sh                 # меню + рабочий стол
#   bash desktop.sh --menu-only     # только меню
#   bash desktop.sh --desktop-only  # только рабочий стол
#   bash desktop.sh --remove        # убрать ярлыки
#   bash desktop.sh --status        # что уже стоит
#
# Ничего не ставит в систему и не требует sudo: только пишет ярлыки и
# иконку в домашний каталог. Вся работа — в r2shortcut.py, чтобы то же
# самое умела кнопка в окне программы.

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

command -v python3 >/dev/null || {
  echo "нет python3 — установите: sudo apt install python3"
  exit 1
}

exec python3 "$HERE/r2shortcut.py" "$@"
