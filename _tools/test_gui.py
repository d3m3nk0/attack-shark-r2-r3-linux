"""Проверка интерфейса без ручного кликания: тема, язык, страницы."""
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "r2-linux"))
# Не трогаем настоящие настройки пользователя.
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="r2gui-test-")
os.environ["XDG_CONFIG_HOME"] = os.environ["APPDATA"]

import r2gui  # noqa: E402
import r2i18n  # noqa: E402
import r2theme  # noqa: E402


def pump(app, seconds=1.0):
    end = time.time() + seconds
    while time.time() < end:
        app.update()
        app.update_idletasks()
        time.sleep(0.03)


def expect(condition, message):
    if not condition:
        raise SystemExit("FAIL: " + message)
    print("ok:", message)


app = r2gui.App(demo=True, demo_keyboard=True)
pump(app, 1.2)
print("model:", app.model, "| info:", app.info_var.get(), "| status:", app.status_var.get())
print("busy:", app.busy, "| dev:", app.dev)

expect(app.model is not None and app.model["name"] == "R2", "демо-мышь опознана как R2")
expect("K552" in app.home_kbd_title.cget("text"), "клавиатура на главной")
expect(app.home_mouse_title.cget("text") == "R2", "модель на главной")

# смена темы
app.set_theme("light")
pump(app, 0.6)
expect(r2theme.palette("light").name == "light", "палитра светлая")
expect(app.cget("bg") == r2theme.LIGHT.BG, "фон окна перекрашен")
expect(app.home_mouse_title.cget("text") == "R2", "данные после смены темы на месте")

# смена языка
app.set_language("en")
pump(app, 0.8)
expect(app.nav_items["home"][2].cget("text") == "Home", "меню переведено")
expect(app.home_kbd_title.cget("text").startswith("Redragon"), "клавиатура на месте")

# страницы
for key in ("settings", "dpi", "buttons", "info", "home"):
    app._select(key)
    pump(app, 0.15)
    expect(app.current == key, "открыта страница " + key)

app.set_theme("dark")
pump(app, 0.6)
expect(app.nav_items["home"][2].cget("text") == "Home", "английский сохранился")

if r2i18n.MISSING:
    print("нет перевода:", len(r2i18n.MISSING))
    for text in sorted(r2i18n.MISSING):
        print("  ", repr(text))
else:
    print("ok: все строки переведены")

app.destroy()
print("PASS")
