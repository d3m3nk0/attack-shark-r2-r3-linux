#!/usr/bin/env bash
# check.sh — проверка на Linux ПЕРЕД всем остальным.
#
# Скрипт не меняет настроек. Единственная запись — раздел 3c: он читает блок
# настроек и отправляет его обратно без изменений (байты 11/17/18 приводятся
# к константам штатного драйвера). Так проверяется канал записи, а значения
# остаются теми же. Перед этим делается копия в r2-backup-before-write.json.
#
# Результат: файл r2-check-ДАТА.txt рядом со скриптом + сводка на экране.
#
# Запуск:        bash check.sh
# Если нужен root: sudo bash check.sh
#
# Пришлите этот файл — по нему видно, нашлась ли мышь и читается ли она.

set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE" || exit 1

OUT="r2-check-$(date +%Y%m%d-%H%M%S).txt"
PY=python3

say()  { printf '%s\n' "$*" | tee -a "$OUT"; }
step() { printf '\n===== %s =====\n' "$*" | tee -a "$OUT"; }

if ! command -v "$PY" >/dev/null 2>&1; then
  echo "Нет python3. Установите: sudo apt install python3"
  exit 1
fi

{
  echo "дата:  $(date -Is)"
  echo "ядро:  $(uname -srm)"
  echo "система: $(. /etc/os-release 2>/dev/null && echo "$PRETTY_NAME")"
  echo "сессия: ${XDG_CURRENT_DESKTOP:-?} / ${XDG_SESSION_TYPE:-?}"
  echo "python: $($PY --version 2>&1)"
  echo "папка:  $HERE"
  echo "root:   $(if [ "$(id -u)" -eq 0 ]; then echo да; else echo нет; fi)"
} >> "$OUT"

say ""
say "Отчёт: $HERE/$OUT"

# 1. Без устройства: правильность сборки кадров.
step "1/4 САМОПРОВЕРКА (без устройства)"
$PY r2ctl.py selftest 2>&1 | tee -a "$OUT"

# 2. Что подключено. Теперь detect видит мышь даже без прав — через /sys.
step "2/4 ПОИСК УСТРОЙСТВА"
DETECT="$($PY r2ctl.py detect 2>&1)"
printf '%s\n' "$DETECT" | tee -a "$OUT"

# 2b. Интерфейсы ATTACK SHARK по sysfs: видно, какой это MI_xx.
say ""
say "узлы ATTACK SHARK в sysfs (HID_PHYS .../inputN = интерфейс N):"
found=0
for d in /dev/hidraw*; do
  [ -e "$d" ] || continue
  u="/sys/class/hidraw/$(basename "$d")/device/uevent"
  [ -r "$u" ] || continue
  grep -q 'HID_ID=0003:00003151' "$u" 2>/dev/null || continue
  name="$(awk -F= '/^HID_NAME=/{print $2}' "$u")"
  phys="$(awk -F= '/^HID_PHYS=/{print $2}' "$u")"
  say "  $(basename "$d"): ${name:-?}  [${phys:-?}]"
  found=1
done
[ "$found" -eq 0 ] && say "  нет узлов с VID 3151"

NEED_ROOT=0
case "$DETECT" in
  *"без прав на открытие"*) NEED_ROOT=1 ;;
esac

# 3. Чтение настроек — только если узел реально открылся.
step "3/4 ЧТЕНИЕ НАСТРОЕК"
if [ "$NEED_ROOT" -eq 1 ] && [ "$(id -u)" -ne 0 ]; then
  say "Устройство видно, но без root узел не открывается."
  say ""
  say "Полная проверка одной командой:"
  say "    sudo bash check.sh"
  say ""
  say "Либо один раз установите правило (дальше без sudo):"
  say "    sudo bash install.sh    (затем переподключить приёмник)"
elif [ "$(id -u)" -eq 0 ] || [ "$NEED_ROOT" -eq 0 ]; then
  $PY r2ctl.py info 2>&1 | tee -a "$OUT"
  step "3b/4 DPI"
  $PY r2ctl.py dpi --raw 2>&1 | tee -a "$OUT"
  step "3c/4 ПРОВЕРКА ЗАПИСИ (ничего не меняем)"
  say "Сначала копия текущих настроек, потом запись того же самого обратно."
  $PY r2ctl.py backup --out r2-backup-before-write.json 2>&1 | tee -a "$OUT"
  say ""
  $PY r2ctl.py roundtrip 2>&1 | tee -a "$OUT"
fi

# 4. Окружение: что ещё видно и чего не хватает.
step "4/4 ОКРУЖЕНИЕ"
if command -v lsusb >/dev/null 2>&1; then
  if lsusb 2>/dev/null | grep -Eqi '3151:|0c45:|320f:'; then
    lsusb 2>&1 | grep -Ei '3151:|0c45:|320f:' | tee -a "$OUT"
  else
    say "  среди USB-устройств нет 3151/0c45/320f"
  fi
else
  say "lsusb не установлен (sudo apt install usbutils)"
fi

say ""
say "узлы hidraw:"
for d in /dev/hidraw*; do
  [ -e "$d" ] || continue
  say "  $(ls -l "$d" 2>/dev/null | awk '{print $1, $3":"$4, $NF}')"
done

if [ -f /etc/udev/rules.d/90-attackshark-r2.rules ]; then
  say "udev-правило: установлено"
else
  say "udev-правило: НЕ установлено (sudo bash install.sh)"
fi

if $PY -c "import tkinter" 2>/dev/null; then
  say "Tk для GUI: есть"
else
  say "Tk для GUI: НЕТ (sudo apt install python3-tk)"
fi

say ""
say "Готово. Пришлите файл: $HERE/$OUT"
exit 0
