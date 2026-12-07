#!/usr/bin/env bash
# diagnose.sh — собрать всё, что нужно для поддержки мыши Attack Shark R2
# и клавиатуры Redragon K552RGB-1 под Linux.
#
# Скрипт ТОЛЬКО ЧИТАЕТ. Он ничего не пишет в устройства и не меняет настройки.
#
# Запуск:  bash diagnose.sh
# Результат: файл r2-diag.txt рядом со скриптом + краткая сводка на экране.
#
# Пришлите этот файл — по нему видно точную ревизию железа и протокол.

set +e

OUT="${1:-r2-diag.txt}"
: > "$OUT"

say() { printf '%s\n' "$*" | tee -a "$OUT"; }
head1() { printf '\n===== %s =====\n' "$*" >> "$OUT"; }

head1 "СИСТЕМА"
{
  echo "дата: $(date -Is)"
  echo "ядро: $(uname -srm)"
  . /etc/os-release 2>/dev/null && echo "дистрибутив: $PRETTY_NAME"
  echo "сессия: ${XDG_CURRENT_DESKTOP:-?} / ${XDG_SESSION_TYPE:-?}"
  echo "python3: $(python3 --version 2>&1)"
  echo "пользователь: $(id -un)   группы: $(id -Gn)"
} >> "$OUT"

head1 "USB: ОБЩИЙ СПИСОК"
if command -v lsusb >/dev/null 2>&1; then
  lsusb >> "$OUT" 2>&1
else
  echo "lsusb не установлен (sudo apt install usbutils)" >> "$OUT"
fi

for VID in 3151 0c45 320f; do
  head1 "USB ДЕТАЛЬНО: VID $VID"
  if command -v lsusb >/dev/null 2>&1; then
    lsusb -v -d "$VID:" >> "$OUT" 2>&1
  fi
done

head1 "HIDRAW: УЗЛЫ И ПРАВА"
ls -l /dev/hidraw* >> "$OUT" 2>&1
echo >> "$OUT"
for d in /sys/class/hidraw/hidraw*; do
  [ -e "$d" ] || continue
  echo "--- $d" >> "$OUT"
  cat "$d/device/uevent" >> "$OUT" 2>/dev/null
  echo >> "$OUT"
done

head1 "HIDRAW: ДЕСКРИПТОРЫ ОТЧЁТОВ (hex)"
for d in /sys/class/hidraw/hidraw*; do
  [ -e "$d" ] || continue
  name=$(basename "$d")
  if [ -r "$d/device/report_descriptor" ]; then
    echo "--- $name" >> "$OUT"
    od -An -v -tx1 "$d/device/report_descriptor" | tr -s ' ' | sed 's/^ //' >> "$OUT"
    echo >> "$OUT"
  else
    echo "--- $name: дескриптор недоступен без root (это нормально)" >> "$OUT"
  fi
done

head1 "ИМЕНА УСТРОЙСТВ В /sys"
for d in /sys/class/hidraw/hidraw*; do
  [ -e "$d" ] || continue
  echo "$(basename "$d"): $(cat "$d/device/name" 2>/dev/null)" >> "$OUT"
done

head1 "UDEV-ПРАВИЛА"
ls -l /etc/udev/rules.d/ 2>/dev/null | grep -Ei 'hidraw|kz|shark|redragon|rgb|keyboard' >> "$OUT"
echo "(если пусто — правил нет)" >> "$OUT"

head1 "ЯДРО: hid-сообщения о подключении"
if command -v dmesg >/dev/null 2>&1; then
  dmesg 2>/dev/null | grep -Ei 'usb .*(3151|0c45|320f|attack|shark|redragon|k552)' | tail -n 40 >> "$OUT"
fi
echo "(если пусто — нужен sudo dmesg, необязательно)" >> "$OUT"

# --------------------------------------------------------------- сводка
head1 "СВОДКА"

say ""
say "Найденные устройства (VID:PID):"

hooks=$(command -v lsusb >/dev/null 2>&1 && lsusb | grep -Ei '3151:|0c45:|320f:')
if [ -n "$hooks" ]; then
  printf '%s\n' "$hooks" | sed 's/^/  /' | tee -a "$OUT"
else
  say "  ничего из 3151 / 0c45 / 320f не подключено."
  echo "  ничего из 3151 / 0c45 / 320f не подключено." >> "$OUT"
fi

say ""
say "Узлы hidraw:"
for d in /dev/hidraw*; do
  [ -e "$d" ] || continue
  say "  $d"
done

say ""
say "Готово. Отчёт: $(pwd)/$OUT"
say "Пришлите этот файл — по нему определяются ревизия мыши и чип клавиатуры."
