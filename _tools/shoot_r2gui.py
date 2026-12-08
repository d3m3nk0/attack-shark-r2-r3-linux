"""Запустить r2gui с аргументами, при желании снять окно и погасить процесс."""
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
GUI = os.path.join(ROOT, "r2-linux", "r2gui.py")
GRAB = os.path.join(HERE, "grab_win.py")
# grab_win.py нужен Pillow: у системного Python его нет, берём встроенный.
BUNDLED = os.path.join(os.path.expanduser("~"), ".dsh", "dsh-runtimes",
                       "dsh-primary-runtime", "dependencies", "python",
                       "python.exe")
GRAB_PY = BUNDLED if os.path.exists(BUNDLED) else sys.executable


def run(args, out=None, wait=4.0, title="ATTACK SHARK", timeout=9):
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    # настройки темы/языка пишутся в профиль — для снимков берём временный
    env["APPDATA"] = tempfile.mkdtemp(prefix="r2gui-shot-")
    env["XDG_CONFIG_HOME"] = env["APPDATA"]
    log = tempfile.NamedTemporaryFile(prefix="r2gui-", suffix=".log",
                                      delete=False)
    err = tempfile.NamedTemporaryFile(prefix="r2gui-", suffix=".err",
                                      delete=False)
    proc = subprocess.Popen([sys.executable, GUI] + list(args),
                            cwd=os.path.dirname(GUI), env=env,
                            stdout=log, stderr=err, stdin=subprocess.DEVNULL)
    shot = ""
    try:
        time.sleep(wait)
        if out:
            res = subprocess.run([GRAB_PY, GRAB, out, title],
                                 capture_output=True, text=True,
                                 encoding="utf-8", errors="replace")
            shot = (res.stdout or "") + (res.stderr or "")
        try:
            proc.wait(timeout=max(1.0, timeout - wait))
        except subprocess.TimeoutExpired:
            proc.terminate()
            proc.wait(5)
    finally:
        if proc.poll() is None:
            proc.kill()
    time.sleep(0.2)
    log.close()
    err.close()
    text = open(log.name, encoding="utf-8", errors="replace").read()
    errors = open(err.name, encoding="utf-8", errors="replace").read()
    os.unlink(log.name)
    os.unlink(err.name)
    print("--- stdout ---")
    print(text.strip() or "(пусто)")
    print("--- stderr ---")
    print(errors.strip() or "(пусто)")
    if shot.strip():
        print("--- grab ---")
        print(shot.strip())
    print("--- exit:", proc.returncode, "---")


if __name__ == "__main__":
    args = sys.argv[1:]
    out = None
    title = "ATTACK SHARK"
    if "--out" in args:
        index = args.index("--out")
        out = args[index + 1]
        del args[index:index + 2]
    if "--title" in args:
        index = args.index("--title")
        title = args[index + 1]
        del args[index:index + 2]
    run(args, out=out, title=title)
