#!/usr/bin/env bash
# start.sh — меню запуска для ATTACK SHARK R2/R3 на Linux.
#
#   bash start.sh
#
# Первый пункт — проверка. С неё и надо начинать.

set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE" || exit 1

PY=python3

pause() { printf '\nНажмите Enter...'; read -r _ || true; }

while true; do
  clear 2>/dev/null || true
  cat <<'MENU'
============================================================
  ATTACK SHARK R2 / R3 — настройка под Linux
============================================================
  1) Проверка (безопасно, только чтение)
  2) Графический конфигуратор
  3) Прочитать настройки (CLI)
  4) Показать таблицу DPI
  5) Сделать резервную копию настроек
  6) Установить в систему (sudo: r2ctl / r2gui / udev)
  7) Полная диагностика (diagnose.sh)
  8) Справка по командам
  9) Ярлык в меню и на рабочем столе (desktop.sh)
  0) Выход
============================================================
MENU
  printf 'Выбор: '
  read -r choice || exit 0

  case "$choice" in
    1) bash "$HERE/check.sh"; pause ;;
    2) $PY "$HERE/r2gui.py" ;;
    3) $PY "$HERE/r2ctl.py" info; pause ;;
    4) $PY "$HERE/r2ctl.py" dpi; pause ;;
    5)
      $PY "$HERE/r2ctl.py" backup; pause
      ;;
    6) sudo bash "$HERE/install.sh"; pause ;;
    7) bash "$HERE/diagnose.sh"; pause ;;
    8) $PY "$HERE/r2ctl.py" --help; pause ;;
    9) bash "$HERE/desktop.sh"; pause ;;
    0) exit 0 ;;
    *) ;;
  esac
done
