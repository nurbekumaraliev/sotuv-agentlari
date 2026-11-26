"""Instagram (rasmiy Instagram API, "Instagram Login" usuli): Reels joylash va direkt xabarlar.

Kerak (.env, sozlash oynasi yozadi):
  IG_TOKEN       - Meta ilovasidagi "Generate token" dan olingan uzoq muddatli token (60 kun, avtomatik yangilanadi)
  IG_USER_ID     - Instagram professional akkaunt ID (oyna o'zi topadi)
  IG_USERNAME
"""
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

import config

V = config.env("META_API_VERSION", "v23.0")
GRAPH = f"https://graph.instagram.com/{V}"
RUPLOAD = f"https://rupload.facebook.com/ig-api-upload/{V}"


class XatoIG(Exception):
    pass


def _tekshir(r):
    try:
        d = r.json()
    except ValueError:
        raise XatoIG(f"Instagram javobi tushunarsiz (HTTP {r.status_code})")
    if r.status_code >= 400 or "error" in d:
        e = d.get("error", {})
        raise XatoIG(e.get("message") or f"HTTP {r.status_code}")
    return d


def ulangan():
    config.env_yukla()
    return bool(config.env("IG_TOKEN"))


def token():
    config.env_yukla()
    t = config.env("IG_TOKEN")
    if not t:
        raise XatoIG("Instagram ulanmagan. /sozlash orqali ulang.")
    return t


def men(tok=None):
    r = requests.get(f"{GRAPH}/me", params={"fields": "user_id,username,name", "access_token": tok or token()}, timeout=30)
    return _tekshir(r)


def token_yangila(majburiy=False):
    """Uzoq muddatli tokenni har 7 kunda yangilaydi (60 kunlik muddat qayta boshlanadi)."""
    sana = float(config.env("IG_TOKEN_SANA", "0") or 0)
    if not majburiy and time.time() - sana < 7 * 86400:
        return False
    r = requests.get("https://graph.instagram.com/refresh_access_token",
                     params={"grant_type": "ig_refresh_token", "access_token": token()}, timeout=30)
    d = _tekshir(r)
    config.env_yoz(IG_TOKEN=d["access_token"], IG_TOKEN_SANA=str(int(time.time())))
    return True


# ------------------------------------------------------------------ Reels joylash
def reels_joyla(video_fayl, caption="", holat_fn=print):
    """Videoni to'g'ridan-to'g'ri yuklaydi (resumable upload), Reels qilib joylaydi, havolani qaytaradi."""
    tok = token()
    fayl = Path(video_fayl)
    d = _tekshir(requests.post(f"{GRAPH}/me/media", data={
        "media_type": "REELS", "upload_type": "resumable", "caption": caption[:2200],
        "share_to_feed": "true", "access_token": tok}, timeout=60))
    konteyner = d["id"]
    holat_fn("   ⬆️  Instagram'ga yuklanmoqda...")
    with open(fayl, "rb") as f:
        r = requests.post(f"{RUPLOAD}/{konteyner}", data=f, timeout=600, headers={
            "Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(fayl.stat().st_size)})
    _tekshir(r)
    holat_fn("   ⏳ Instagram videoni qayta ishlamoqda...")
    for _ in range(60):
        s = _tekshir(requests.get(f"{GRAPH}/{konteyner}", params={"fields": "status_code,status", "access_token": tok}, timeout=30))
        if s.get("status_code") == "FINISHED":
            break
        if s.get("status_code") in ("ERROR", "EXPIRED"):
            raise XatoIG(f"Instagram videoni qabul qilmadi: {s.get('status')}")
        time.sleep(5)
    else:
        raise XatoIG("Instagram videoni 5 daqiqada qayta ishlay olmadi.")
    p = _tekshir(requests.post(f"{GRAPH}/me/media_publish", data={"creation_id": konteyner, "access_token": tok}, timeout=60))
    try:
        m = _tekshir(requests.get(f"{GRAPH}/{p['id']}", params={"fields": "permalink", "access_token": tok}, timeout=30))
        return m.get("permalink", "")
    except XatoIG:
        return ""


# ------------------------------------------------------------------ Direkt
def suhbatlar(limit=20):
    d = _tekshir(requests.get(f"{GRAPH}/me/conversations", params={
        "platform": "instagram", "fields": "id,updated_time,participants", "limit": limit,
        "access_token": token()}, timeout=30))
    return d.get("data", [])


def xabarlar(suhbat_id):
    """Eng oxirgi xabarlar (yangisi birinchi)."""
    d = _tekshir(requests.get(f"{GRAPH}/{suhbat_id}", params={
        "fields": "messages{id,created_time,from,to,message,attachments}", "access_token": token()}, timeout=30))
    return d.get("messages", {}).get("data", [])


def yubor(igsid, matn):
    d = _tekshir(requests.post(f"{GRAPH}/me/messages", timeout=30,
                               headers={"Authorization": f"Bearer {token()}"},
                               json={"recipient": {"id": igsid}, "message": {"text": matn[:1000]}}))
    return d.get("message_id", "")


def vaqt(s):
    """'2026-11-26T12:00:00+0000' -> unix vaqt."""
    try:
        return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S%z").timestamp()
    except Exception:
        return 0.0


def hozir():
    return datetime.now(timezone.utc).timestamp()
