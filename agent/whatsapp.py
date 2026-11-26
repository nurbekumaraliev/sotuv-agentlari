"""WhatsApp (rasmiy WhatsApp Cloud API, Meta): xabar olish va yuborish, video yuborish.

Kerak (.env, sozlash oynasi yozadi):
  WA_TOKEN        - doimiy token (System User token)
  WA_PHONE_ID     - Phone number ID
  WA_WABA_ID      - WhatsApp Business Account ID
  META_APP_ID, META_APP_SECRET - xabarlar kelishi (webhook) uchun
  WA_VERIFY       - avtomatik yaratiladi
"""
import hashlib
import hmac
import json
import secrets
from pathlib import Path

import requests

import config

V = config.env("META_API_VERSION", "v23.0")
GRAPH = f"https://graph.facebook.com/{V}"
SUHBATLAR = config.DATA / "wa_suhbatlar.json"


class XatoWA(Exception):
    pass


def _tekshir(r):
    try:
        d = r.json()
    except ValueError:
        raise XatoWA(f"WhatsApp javobi tushunarsiz (HTTP {r.status_code})")
    if r.status_code >= 400 or "error" in d:
        e = d.get("error", {})
        raise XatoWA(e.get("error_user_msg") or e.get("message") or f"HTTP {r.status_code}")
    return d


def ulangan():
    config.env_yukla()
    return bool(config.env("WA_TOKEN") and config.env("WA_PHONE_ID"))


def _h():
    return {"Authorization": f"Bearer {config.env('WA_TOKEN')}"}


def raqam_info(token=None, phone_id=None):
    r = requests.get(f"{GRAPH}/{phone_id or config.env('WA_PHONE_ID')}",
                     params={"fields": "display_phone_number,verified_name"},
                     headers={"Authorization": f"Bearer {token or config.env('WA_TOKEN')}"}, timeout=30)
    return _tekshir(r)


def matn_yubor(wa_id, matn):
    d = _tekshir(requests.post(f"{GRAPH}/{config.env('WA_PHONE_ID')}/messages", headers=_h(), timeout=30, json={
        "messaging_product": "whatsapp", "to": wa_id, "type": "text", "text": {"body": matn[:4096]}}))
    return d["messages"][0]["id"]


def oqildi(message_id):
    try:
        requests.post(f"{GRAPH}/{config.env('WA_PHONE_ID')}/messages", headers=_h(), timeout=15, json={
            "messaging_product": "whatsapp", "status": "read", "message_id": message_id})
    except Exception:
        pass


def video_yukla(fayl):
    p = Path(fayl)
    if p.stat().st_size > 16 * 1024 * 1024:
        raise XatoWA("Video 16 MB dan katta: WhatsApp qabul qilmaydi.")
    with open(p, "rb") as f:
        d = _tekshir(requests.post(f"{GRAPH}/{config.env('WA_PHONE_ID')}/media", headers=_h(), timeout=300,
                                   data={"messaging_product": "whatsapp", "type": "video/mp4"},
                                   files={"file": (p.name, f, "video/mp4")}))
    return d["id"]


def video_yubor(wa_id, media_id, caption=""):
    return _tekshir(requests.post(f"{GRAPH}/{config.env('WA_PHONE_ID')}/messages", headers=_h(), timeout=30, json={
        "messaging_product": "whatsapp", "to": wa_id, "type": "video",
        "video": {"id": media_id, "caption": caption[:1024]}}))


# ------------------------------------------------------------------ webhook
def verify_token():
    t = config.env("WA_VERIFY")
    if not t:
        t = secrets.token_urlsafe(16)
        config.env_yoz(WA_VERIFY=t)
    return t


def webhook_ula(callback_url):
    """Meta ilovasiga yangi tunnel manzilini yozadi (har ishga tushganda avtomatik)."""
    app_id, sec = config.env("META_APP_ID"), config.env("META_APP_SECRET")
    if not app_id or not sec:
        raise XatoWA("META_APP_ID / META_APP_SECRET yo'q. /sozlash orqali kiriting.")
    _tekshir(requests.post(f"{GRAPH}/{app_id}/subscriptions", timeout=60, data={
        "object": "whatsapp_business_account", "callback_url": callback_url,
        "verify_token": verify_token(), "fields": "messages", "access_token": f"{app_id}|{sec}"}))
    if config.env("WA_WABA_ID"):
        _tekshir(requests.post(f"{GRAPH}/{config.env('WA_WABA_ID')}/subscribed_apps", headers=_h(), timeout=30))


def imzo_togri(body: bytes, sarlavha: str) -> bool:
    sec = config.env("META_APP_SECRET")
    if not sec:
        return False
    kutilgan = "sha256=" + hmac.new(sec.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(kutilgan, sarlavha or "")


def xabarlarni_ajrat(payload):
    """Webhook JSON -> [(wa_id, ism, matn, message_id, vaqt)]"""
    out = []
    for e in payload.get("entry", []):
        for ch in e.get("changes", []):
            v = ch.get("value", {})
            ismlar = {c.get("wa_id"): c.get("profile", {}).get("name", "") for c in v.get("contacts", [])}
            for m in v.get("messages", []):
                t = m.get("type")
                if t == "text":
                    matn = m["text"].get("body", "")
                elif t == "button":
                    matn = m["button"].get("text", "")
                elif t == "interactive":
                    i = m["interactive"]
                    matn = (i.get("button_reply") or i.get("list_reply") or {}).get("title", "")
                else:
                    matn = {"image": "[rasm yubordi]", "audio": "[ovozli xabar yubordi]", "video": "[video yubordi]",
                            "sticker": "[stiker yubordi]", "document": "[fayl yubordi]",
                            "location": "[joylashuv yubordi]"}.get(t, "[xabar yubordi]")
                    cap = (m.get(t) or {}).get("caption")
                    if cap:
                        matn += " " + cap
                out.append((m["from"], ismlar.get(m["from"], ""), matn, m["id"], int(m.get("timestamp", 0))))
    return out


# ------------------------------------------------------------------ suhbat tarixi (Cloud API tarix bermaydi)
def suhbatlar_yukla():
    try:
        return json.loads(SUHBATLAR.read_text(encoding="utf-8"))
    except Exception:
        return {}


def suhbatga_qosh(wa_id, role, matn, vaqt, ism=""):
    d = suhbatlar_yukla()
    s = d.setdefault(wa_id, {"ism": ism, "xabarlar": []})
    if ism:
        s["ism"] = ism
    s["xabarlar"] = (s["xabarlar"] + [{"role": role, "content": matn, "t": vaqt}])[-30:]
    SUHBATLAR.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
