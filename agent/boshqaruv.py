"""AI sotuvchini fonda yoqish / o'chirish / holatini ko'rish.

  python agent/boshqaruv.py start     # yoqish (kompyuter yoqiq turguncha ishlaydi)
  python agent/boshqaruv.py stop      # o'chirish
  python agent/boshqaruv.py holat     # ishlayaptimi?
  python agent/boshqaruv.py log       # oxirgi yozuvlar
"""
import json
import os
import subprocess
import sys
import time

import config


def ishlayapti():
    if not config.PID.exists():
        return None
    try:
        pid = int(config.PID.read_text())
    except ValueError:
        return None
    if os.name == "nt":
        r = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True)
        return pid if str(pid) in r.stdout else None
    try:
        os.kill(pid, 0)
        return pid
    except OSError:
        return None


def start():
    pid = ishlayapti()
    if pid:
        print(f"✅ AI sotuvchi allaqachon ishlayapti (PID {pid}).")
        return
    skript = config.ROOT / "agent" / "sotuvchi.py"
    log = open(config.DATA / "sotuvchi_konsol.log", "a", encoding="utf-8")
    kw = dict(stdout=log, stderr=log, stdin=subprocess.DEVNULL, cwd=str(config.ROOT))
    if os.name == "nt":
        kw["creationflags"] = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED | NEW_GROUP | NO_WINDOW
    else:
        kw["start_new_session"] = True
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    p = subprocess.Popen([sys.executable, str(skript)], env=env, **kw)
    config.PID.write_text(str(p.pid))
    time.sleep(8)
    if p.poll() is not None:
        print("❗ AI sotuvchi ishga tushmadi. Sababi:")
        print(oxiri(15))
        return
    print(f"✅ Kuzatuvchi ishga tushdi (PID {p.pid}).")
    print(oxiri(3))


def stop():
    pid = ishlayapti()
    if not pid:
        print("AI sotuvchi ishlamayapti.")
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(pid), "/F", "/T"], capture_output=True)
    else:
        os.kill(pid, 15)
    config.PID.unlink(missing_ok=True)
    print("⏹  AI sotuvchi o'chirildi.")


def oxiri(n=20):
    if not config.LOG.exists():
        return "(log yo'q)"
    return "\n".join(config.LOG.read_text(encoding="utf-8", errors="ignore").splitlines()[-n:])


def holat():
    pid = ishlayapti()
    if not pid:
        print("⏹  AI sotuvchi o'chiq. Yoqish: python agent/boshqaruv.py start")
        return
    try:
        h = json.loads(config.HOLAT.read_text(encoding="utf-8"))
        oldin = int(time.time() - h["vaqt"])
        print(f"✅ Ishlayapti (PID {pid}): {', '.join(h.get('kanallar', []))}. Oxirgi signal {oldin} s oldin.")
    except Exception:
        print(f"✅ Ishlayapti (PID {pid}).")


if __name__ == "__main__":
    buyruq = sys.argv[1] if len(sys.argv) > 1 else "holat"
    {"start": start, "stop": stop, "holat": holat, "log": lambda: print(oxiri(30))}.get(buyruq, holat)()
