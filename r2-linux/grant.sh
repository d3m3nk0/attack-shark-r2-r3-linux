#!/usr/bin/env bash
# grant.sh — выдать доступ к hidraw без root: ставит только udev-правило.
#
#   bash grant.sh          # пароль спросит pkexec (окно, без терминала)
#   sudo bash grant.sh     # если pkexec недоступен
#
# Ничего не пишет в мышь и не трогает /usr/local — только
# /etc/udev/rules.d/90-attackshark-r2.rules и перезагрузка правил udev.

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RULE_SRC="$HERE/90-attackshark-r2.rules"
RULE_DST="/etc/udev/rules.d/90-attackshark-r2.rules"

if [ "$(id -u)" -ne 0 ]; then
  if command -v pkexec >/dev/null 2>&1; then
    exec pkexec bash "${BASH_SOURCE[0]}" "$@"
  fi
  echo "Нужны права root: sudo bash $0" >&2
  exit 1
fi

if [ ! -f "$RULE_SRC" ]; then
  echo "Не найден файл правил: $RULE_SRC" >&2
  exit 1
fi

echo "==> $RULE_DST"
install -m 0644 "$RULE_SRC" "$RULE_DST"

echo "==> перезагрузка правил udev"
udevadm control --reload-rules
udevadm trigger --action=change --subsystem-match=hidraw || true
udevadm settle || true

echo
echo "Готово. Права на hidraw выданы без перезагрузки."
echo "Если мышь всё ещё не открывается — переподключите приёмник один раз."
