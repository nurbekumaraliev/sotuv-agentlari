"""Umumiy sozlamalar: papkalar, .env o'qish va yozish."""
import os
import sys
from pathlib import Path

# Windows konsolida o'zbekcha harflar va emoji to'g'ri chiqishi uchun
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except Exception:
        pass

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / ".mahalliy"          # maxfiy ma'lumotlar: GitHub'ga chiqmaydi
DATA.mkdir(exist_ok=True)
ENV = ROOT / ".env"                 # kalitlar: GitHub'ga chiqmaydi
SESSIYA = DATA / "telegram_sessiya.txt"
MIJOZLAR = DATA / "mijozlar.csv"
PAUZALAR = DATA / "pauzalar.json"
LOG = DATA / "sotuvchi.log"
PID = DATA / "sotuvchi.pid"
HOLAT = DATA / "sotuvchi_holat.json"
VIDEOLAR = ROOT / "videolar"
BIZNES = ROOT / "biznes.md"


def env_yukla():
    try:
        from dotenv import load_dotenv
        load_dotenv(ENV, override=True)
    except ImportError:
        pass


def env(kalit, default=""):
    return os.environ.get(kalit, default).strip()


def env_yoz(**qiymatlar):
    """.env fayliga kalitlarni yozadi (boshqalarini saqlab qoladi)."""
    qatorlar = ENV.read_text(encoding="utf-8").splitlines() if ENV.exists() else []
    qoldi = dict(qiymatlar)
    yangi = []
    for q in qatorlar:
        k = q.split("=", 1)[0].strip()
        if k in qoldi:
            yangi.append(f"{k}={qoldi.pop(k)}")
        else:
            yangi.append(q)
    for k, v in qoldi.items():
        yangi.append(f"{k}={v}")
    ENV.write_text("\n".join(yangi) + "\n", encoding="utf-8")
    for k, v in qiymatlar.items():
        os.environ[k] = str(v)


env_yukla()
