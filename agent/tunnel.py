"""Kompyuterdagi portni internetga vaqtincha ochadi (Cloudflare bepul tunnel, akkaunt shart emas).

WhatsApp xabarlarni faqat internetdagi https manzilga yuboradi, shuning uchun kerak.
"""
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path


def cloudflared():
    p = shutil.which("cloudflared")
    if p:
        return p
    for n in [Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "cloudflared/cloudflared.exe",
              Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")) / "cloudflared/cloudflared.exe",
              Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/WinGet/Links/cloudflared.exe",
              Path("/opt/homebrew/bin/cloudflared"), Path("/usr/local/bin/cloudflared")]:
        if n.exists():
            return str(n)
    return None


class Tunnel:
    def __init__(self, port):
        self.port = port
        self.url = None
        self.proc = None

    def boshla(self, kutish=45):
        exe = cloudflared()
        if not exe:
            raise RuntimeError("cloudflared o'rnatilmagan. Claude Code'da /sozlash ni qayta bering.")
        kw = {}
        if os.name == "nt":
            kw["creationflags"] = 0x08000000  # oynasiz
        self.proc = subprocess.Popen(
            [exe, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{self.port}"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="ignore", **kw)
        topildi = threading.Event()

        def oqi():
            for q in self.proc.stdout:
                m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", q)
                if m and not self.url:
                    self.url = m[0]
                    topildi.set()
        threading.Thread(target=oqi, daemon=True).start()
        if not topildi.wait(kutish):
            self.toxtat()
            raise RuntimeError("Tunnel ochilmadi (internetni tekshiring).")
        time.sleep(3)  # DNS tarqalishi uchun
        return self.url

    def toxtat(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
