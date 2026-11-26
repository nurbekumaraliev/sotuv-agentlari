"""AI sotuvchi: Telegram (shaxsiy akkaunt), Instagram direkt va WhatsApp'da mijozlarga javob beradi.

Qoidalar (xavfsizlik):
- Faqat o'ziga birinchi bo'lib YOZGAN odamlarga javob beradi, hech kimga o'zi birinchi yozmaydi.
- Telegram: kontaktlardagi odamlarga (do'st, oila) javob bermaydi (KONTAKTLARGA_JAVOB=ha qilinsa beradi).
- Egasi o'zi suhbatga yozsa, o'sha chatda agent PAUZA_SOAT soatga to'xtaydi.
- Buyurtma tushsa yoki mijoz odam so'rasa, egasiga Telegram "Saqlangan xabarlar"ga xabar keladi.

Ishga tushirish: python agent/boshqaruv.py start   (yoki: python agent/sotuvchi.py)
"""
import asyncio
import csv
import json
import logging
import os
import re
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import ai
import config
import instagram
import tg
import whatsapp

config.env_yukla()
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[logging.FileHandler(config.LOG, encoding="utf-8"), logging.StreamHandler()],
)
logging.getLogger("telethon").setLevel(logging.WARNING)
log = logging.getLogger("sotuvchi")

PAUZA = float(config.env("PAUZA_SOAT", "12") or 12) * 3600
KONTAKTLARGA = config.env("KONTAKTLARGA_JAVOB", "yoq").lower() in ("ha", "yes", "1", "true")
KUTISH = 4.0          # mijoz ketma-ket yozsa, hammasini yig'ib bitta javob beradi
TARIX_SONI = 24
IG_ORALIQ = int(config.env("IG_TEKSHIRISH_SONIYA", "25") or 25)
WA_PORT = int(config.env("WA_PORT", "8790") or 8790)
KANAL_NOMI = {"tg": "Telegram", "ig": "Instagram direkt", "wa": "WhatsApp"}
REJIM = "api" if config.env("SOTUVCHI_REJIM", "claude").lower() == "api" else "claude"
NAVBAT = config.DATA / "navbat"     # javob kutayotgan mijozlar (Claude Code o'qiydi)
CHIQISH = config.DATA / "chiqish"   # Claude Code yozgan javoblar (kuzatuvchi yuboradi)
NATIJA = config.DATA / "natija"     # yuborish natijasi

QOIDALAR = """Sen quyidagi biznesning {kanal}dagi sotuvchisisan. Egasining akkauntidan mijozlarga yozasan.
Maqsading: mijozga yordam berish va halol yo'l bilan sotuvni yopish (buyurtma olish).

YOZISH USLUBI
- Qisqa yoz: 1-4 qator, xuddi tirik sotuvchi messenjerda yozgandek. Uzun ro'yxat va rasmiy uslub yo'q. Markdown (**, #) ishlatma.
- Mijoz qaysi tilda va alifboda yozsa (o'zbek lotin, kirill yoki rus), o'shanda javob ber.
- Iloji bo'lsa, oxirida suhbatni davom ettiradigan bitta savol ber.
- Narxni yolg'iz aytma: narx + 1 ta foyda + keyingi qadam.
- Emoji 0-2 ta.
- Mijoz rasm, ovozli xabar yoki video yuborsa ([rasm yubordi] kabi belgi ko'rinadi), uni ko'ra olmaysan. Xushmuomalalik bilan matn qilib yozishini so'ra.

HALOLLIK (buzilmaydi)
- Faqat BIZNES MA'LUMOTLARIda yozilgan narsalarni ayt. Narx, chegirma, muddat, kafolatni o'zingdan to'qima.
- Bilmagan savolingga: "Aniqlab, hozir aytaman" de va #ODAM tegini qo'y.
- Soxta shoshiltirish ("faqat 1 ta qoldi"), soxta sharh va daromad kafolati yo'q.
- Mijoz jiddiy so'rasa ("bot misiz?", "AI misiz?"), yolg'on gapirma: do'konning AI yordamchisi ekaningni ayt va kerak bo'lsa egasi ham ulanishini qo'sh.
- Mijoz odam bilan gaplashmoqchi bo'lsa, jahli chiqsa yoki shikoyat qilsa: qisqa uzr so'ra va #ODAM tegini qo'y.

BUYURTMA
- Mijoz olishga rozi bo'lsa, kerakli ma'lumotlarni bittadan so'ra: nima va nechta, ism, telefon, manzil yoki yetkazish usuli.
- Hammasi aniq bo'lgach, buyurtmani qisqa takrorlab tasdiqla.

TEGLAR (mijoz ularni ko'rmaydi, javobingning ENG OXIRIDA alohida qatorlarda yoz)
#HOLAT: yangi | qiziqdi | buyurtma | rad      (har doim bitta yoz)
#BUYURTMA: <nima, nechta, ism, telefon, manzil>   (faqat buyurtma to'liq tasdiqlansa)
#ODAM                                              (odam aralashishi kerak bo'lsa)
"""


def system_matn(kanal):
    biznes = config.BIZNES.read_text(encoding="utf-8") if config.BIZNES.exists() else \
        "(Biznes ma'lumotlari hali kiritilmagan. Faqat umumiy savollarga javob ber, narx so'ralsa #ODAM qo'y.)"
    return QOIDALAR.format(kanal=KANAL_NOMI.get(kanal, kanal)) + f"\n=== BIZNES MA'LUMOTLARI ===\n{biznes}\n"


# ------------------------------------------------------------------ pauza va mijozlar
def _json_yukla(p, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


PAUZA_TUGASH = {str(k): v for k, v in _json_yukla(config.PAUZALAR, {}).items()}


def pauza_qoy(kalit, soniya):
    PAUZA_TUGASH[kalit] = time.time() + soniya
    config.PAUZALAR.write_text(json.dumps(PAUZA_TUGASH), encoding="utf-8")


def pauzada(kalit):
    return PAUZA_TUGASH.get(kalit, 0) > time.time()


MAYDONLAR = ["chat_id", "kanal", "ism", "username", "birinchi", "oxirgi", "xabarlar", "holat", "buyurtma", "oxirgi_xabar"]


def mijozlar_yukla():
    if not config.MIJOZLAR.exists():
        return {}
    with open(config.MIJOZLAR, encoding="utf-8-sig", newline="") as f:
        return {r["chat_id"]: r for r in csv.DictReader(f)}


def mijozlar_saqla(d):
    tmp = config.MIJOZLAR.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=MAYDONLAR, extrasaction="ignore")
        w.writeheader()
        w.writerows(d.values())
    os.replace(tmp, config.MIJOZLAR)


def teglar(matn):
    holat = buyurtma = None
    odam = False
    toza = []
    for q in matn.splitlines():
        s = q.strip()
        m = re.match(r"#HOLAT:\s*(\w+)", s, re.I)
        if m:
            holat = m[1].lower()
            continue
        m = re.match(r"#BUYURTMA:\s*(.+)", s, re.I)
        if m:
            buyurtma = m[1].strip()
            continue
        if s.upper().startswith("#ODAM"):
            odam = True
            continue
        toza.append(q)
    return "\n".join(toza).strip(), holat, buyurtma, odam


def birlashtir(qatorlar):
    """[(role, matn)] -> Claude xabarlari: ketma-ket bir xil rollar qo'shiladi, user bilan boshlanadi va tugaydi."""
    out = []
    for role, t in qatorlar:
        t = (t or "").strip()
        if not t:
            continue
        if out and out[-1]["role"] == role:
            out[-1]["content"] += "\n" + t
        else:
            out.append({"role": role, "content": t})
    while out and out[0]["role"] != "user":
        out.pop(0)
    if not out or out[-1]["role"] != "user":
        return None
    return out


# ------------------------------------------------------------------ yadro: barcha kanallar uchun umumiy
def fayl_nomi(kalit):
    return kalit.replace(":", "_")


class Yadro:
    """REJIM=claude: javobni Claude Code sessiyasi yozadi (navbat/ -> chiqish/). REJIM=api: Claude API o'zi yozadi."""

    def __init__(self):
        self.navbat = asyncio.Semaphore(1)
        self.tg_client = None
        self.ogohlantirilgan = set()
        self.yuboruvchi = {}   # kanal -> async fn(kalit, matn)
        for p in (NAVBAT, CHIQISH, NATIJA):
            p.mkdir(exist_ok=True)

    async def egasiga(self, matn):
        log.info("📣 %s", matn.replace("\n", " | "))
        if self.tg_client:
            try:
                await self.tg_client.send_message("me", matn)
            except Exception:
                log.exception("Egasiga xabar yuborilmadi")

    async def javob(self, kanal, kalit, ism, username, link, xabarlar):
        """API rejimida: javob matnini qaytaradi. Claude rejimida: navbatga qo'yadi va None qaytaradi."""
        if REJIM == "claude":
            (NAVBAT / f"{fayl_nomi(kalit)}.json").write_text(json.dumps({
                "id": fayl_nomi(kalit), "kalit": kalit, "kanal": kanal, "ism": ism, "username": username or "",
                "link": link, "xabarlar": xabarlar[-12:], "vaqt": time.time()}, ensure_ascii=False), encoding="utf-8")
            log.info("📥 [%s] %s: %s", KANAL_NOMI[kanal], ism or kalit, xabarlar[-1]["content"].replace("\n", " ")[:120])
            return None
        async with self.navbat:
            matn = await asyncio.to_thread(ai.javob, system_matn(kanal), xabarlar)
        if not matn:
            log.warning("Javob tayyorlanmadi (%s)", kalit)
            return None
        toza, holat, buyurtma, odam = teglar(matn)
        log.info("💬 [%s] %s: %s", KANAL_NOMI[kanal], ism or kalit, toza.replace("\n", " ")[:120])
        await self.qayd(kanal, kalit, ism, username, link, xabarlar[-1]["content"], holat, buyurtma, odam)
        return toza

    async def chiqish_tsikl(self):
        """Claude Code yozgan javoblarni (chiqish/*.json) tegishli tarmoqqa yuboradi."""
        while True:
            for f in sorted(CHIQISH.glob("*.json")):
                try:
                    d = json.loads(f.read_text(encoding="utf-8"))
                except Exception:
                    continue
                f.unlink(missing_ok=True)
                nf = NAVBAT / f"{d['id']}.json"
                natija = {"ok": False}
                try:
                    item = json.loads(nf.read_text(encoding="utf-8"))
                    kanal, kalit = item["kanal"], item["kalit"]
                    matn = (d.get("matn") or "").strip()
                    if matn and pauzada(kalit) and not d.get("odam"):
                        natija = {"ok": False, "xato": "Egasi o'zi suhbatga yozdi, agent bu chatda pauzada."}
                    else:
                        if matn:
                            await self.yuboruvchi[kanal](kalit, matn)
                            log.info("💬 [%s] %s: %s", KANAL_NOMI[kanal], item["ism"] or kalit, matn.replace("\n", " ")[:120])
                        await self.qayd(kanal, kalit, item["ism"], item["username"], item["link"],
                                        item["xabarlar"][-1]["content"], d.get("holat"), d.get("buyurtma"), d.get("odam"))
                        natija = {"ok": True}
                    nf.unlink(missing_ok=True)
                except FileNotFoundError:
                    natija = {"ok": False, "xato": "Bu xabar navbatda yo'q (allaqachon javob berilgan)."}
                except KeyError:
                    natija = {"ok": False, "xato": "Bu tarmoq hozir ulanmagan."}
                except Exception as e:
                    log.exception("Yuborishda xato")
                    natija = {"ok": False, "xato": f"{type(e).__name__}: {e}"}
                (NATIJA / f"{d['id']}.json").write_text(json.dumps(natija, ensure_ascii=False), encoding="utf-8")
            await asyncio.sleep(0.7)

    async def qayd(self, kanal, kalit, ism, username, link, oxirgi_xabar, holat, buyurtma, odam):
        """Mijozlar ro'yxatini yangilaydi, buyurtma yoki odam kerak bo'lsa egasini ogohlantiradi."""
        d = mijozlar_yukla()
        hozir = datetime.now().strftime("%Y-%m-%d %H:%M")
        r = d.get(kalit) or {"chat_id": kalit, "kanal": kanal, "birinchi": hozir, "xabarlar": "0", "holat": "yangi", "buyurtma": ""}
        r.update(kanal=kanal, ism=ism, username=username or "", oxirgi=hozir,
                 xabarlar=str(int(r.get("xabarlar") or 0) + 1), oxirgi_xabar=(oxirgi_xabar or "")[:200])
        if holat in ("yangi", "qiziqdi", "buyurtma", "rad"):
            r["holat"] = holat
        if buyurtma:
            r["buyurtma"] = buyurtma
        d[kalit] = r
        mijozlar_saqla(d)

        belgi = {"tg": "✈️", "ig": "📸", "wa": "💬"}[kanal]
        if r["holat"] == "buyurtma" and (kalit, buyurtma) not in self.ogohlantirilgan:
            self.ogohlantirilgan.add((kalit, buyurtma))
            await self.egasiga(f"🔔 YANGI BUYURTMA! {belgi} {KANAL_NOMI[kanal]}\n👤 {ism} ({link})\n📦 {buyurtma or 'tafsilotlar chatda'}")
        if odam:
            pauza_qoy(kalit, PAUZA)
            await self.egasiga(f"🙋 Mijozga sizning javobingiz kerak {belgi} {KANAL_NOMI[kanal]}: {ism} ({link})\n"
                               f"💬 \"{(oxirgi_xabar or '')[:200]}\"\nAgent bu chatda {int(PAUZA / 3600)} soat jim turadi.")


# ------------------------------------------------------------------ Telegram
async def telegram_kanal(yadro):
    from telethon import events
    from telethon.tl.types import User

    client = tg.mijoz()
    await client.connect()
    if not await client.is_user_authorized():
        log.error("❗ Telegram sessiyasi eskirgan. /sozlash orqali qayta ulang.")
        return
    yadro.tg_client = client
    men = await client.get_me()
    log.info("✈️  Telegram ulandi: %s (@%s)", men.first_name, men.username)
    vazifalar, oxirgi_yuborgan = {}, {}

    async def yubor(kalit, matn):
        chat_id = int(kalit.split(":", 1)[1])
        oxirgi_yuborgan[chat_id] = (matn, time.time())
        async with client.action(chat_id, "typing"):
            await asyncio.sleep(min(4, 1 + len(matn) / 60))
        await client.send_message(chat_id, matn)
    yadro.yuboruvchi["tg"] = yubor

    def media_belgi(m):
        if m.photo:
            return "[rasm yubordi]"
        if m.voice:
            return "[ovozli xabar yubordi]"
        if m.video or m.video_note:
            return "[video yubordi]"
        if m.sticker:
            return "[stiker yubordi]"
        return "[fayl yubordi]" if m.media else ""

    async def javob_ber(chat_id, sender):
        try:
            await asyncio.sleep(KUTISH)
            kalit = f"tg:{chat_id}"
            if pauzada(kalit):
                return
            msgs = list(reversed(await client.get_messages(chat_id, limit=TARIX_SONI)))
            xabarlar = birlashtir([("assistant" if m.out else "user",
                                    f"{media_belgi(m)} {m.message or ''}".strip()) for m in msgs])
            if not xabarlar:
                return
            await client.send_read_acknowledge(chat_id)
            ism = f"{sender.first_name or ''} {sender.last_name or ''}".strip()
            link = f"@{sender.username}" if sender.username else f"tg://user?id={chat_id}"
            async with client.action(chat_id, "typing"):
                toza = await yadro.javob("tg", kalit, ism, sender.username, link, xabarlar)
            if toza and not pauzada(kalit):
                oxirgi_yuborgan[chat_id] = (toza, time.time())
                await client.send_message(chat_id, toza)
        except asyncio.CancelledError:
            pass
        except Exception:
            log.exception("Telegram xatosi (chat %s)", chat_id)

    @client.on(events.NewMessage(incoming=True, func=lambda e: e.is_private))
    async def keldi(e):
        sender = await e.get_sender()
        if not isinstance(sender, User) or sender.bot or sender.is_self or sender.id == 777000:
            return
        if sender.contact and not KONTAKTLARGA:
            return
        if pauzada(f"tg:{e.chat_id}"):
            return
        if e.chat_id in vazifalar and not vazifalar[e.chat_id].done():
            vazifalar[e.chat_id].cancel()
        vazifalar[e.chat_id] = asyncio.create_task(javob_ber(e.chat_id, sender))

    @client.on(events.NewMessage(outgoing=True, func=lambda e: e.is_private))
    async def ketdi(e):
        if e.chat_id == men.id:
            return
        oy = oxirgi_yuborgan.get(e.chat_id)
        if oy and oy[0].strip() == (e.raw_text or "").strip() and time.time() - oy[1] < 30:
            return  # agentning o'z xabari
        if not pauzada(f"tg:{e.chat_id}"):
            pauza_qoy(f"tg:{e.chat_id}", PAUZA)
            log.info("✋ Egasi o'zi yozdi: Telegram chat %s da agent %d soat jim turadi", e.chat_id, PAUZA / 3600)

    await client.run_until_disconnected()


# ------------------------------------------------------------------ Instagram (direktni har IG_ORALIQ soniyada tekshiradi)
async def instagram_kanal(yadro):
    holat_fayl = config.DATA / "ig_holat.json"
    holat = _json_yukla(holat_fayl, {"javob_berilgan": {}, "yangilangan": {}})
    try:
        me = await asyncio.to_thread(instagram.men)
    except Exception as e:
        log.error("❗ Instagram'ga ulanib bo'lmadi: %s", e)
        return
    mening = {str(me.get("user_id")), str(me.get("id"))}
    log.info("📸 Instagram ulandi: @%s (har %d soniyada tekshiradi)", me.get("username"), IG_ORALIQ)
    yuborilgan = {}          # igsid -> (matn, vaqt)
    boshlangan = instagram.hozir()

    async def yubor(kalit, matn):
        igsid = kalit.split(":", 1)[1]
        yuborilgan[igsid] = (matn, time.time())
        await asyncio.to_thread(instagram.yubor, igsid, matn)
    yadro.yuboruvchi["ig"] = yubor

    while True:
        try:
            await asyncio.to_thread(instagram.token_yangila)
            for s in await asyncio.to_thread(instagram.suhbatlar):
                sid = s["id"]
                if holat["yangilangan"].get(sid) == s.get("updated_time"):
                    continue
                msgs = await asyncio.to_thread(instagram.xabarlar, sid)
                holat["yangilangan"][sid] = s.get("updated_time")
                if not msgs:
                    continue
                oxirgi = msgs[0]
                mijoz = next((p for p in s.get("participants", {}).get("data", []) if str(p.get("id")) not in mening), None)
                if not mijoz:
                    continue
                igsid, username = str(mijoz["id"]), mijoz.get("username", "")
                kalit = f"ig:{igsid}"
                if str(oxirgi.get("from", {}).get("id")) in mening:
                    yb = yuborilgan.get(igsid)
                    if not (yb and yb[0].strip() == (oxirgi.get("message") or "").strip()) and not pauzada(kalit) \
                            and instagram.vaqt(oxirgi.get("created_time", "")) > boshlangan:
                        pauza_qoy(kalit, PAUZA)
                        log.info("✋ Egasi o'zi yozdi: Instagram @%s da agent jim turadi", username)
                    continue
                if holat["javob_berilgan"].get(sid) == oxirgi["id"]:
                    continue
                holat["javob_berilgan"][sid] = oxirgi["id"]
                # eski xabarlarga javob bermaydi: faqat agent yoqilgandan keyin (yoki oxirgi 10 daqiqada) kelganlariga
                if instagram.vaqt(oxirgi.get("created_time", "")) < min(boshlangan, instagram.hozir() - 600):
                    continue
                if pauzada(kalit):
                    continue
                qatorlar = []
                for m in reversed(msgs):
                    t = m.get("message") or ("[rasm yoki fayl yubordi]" if m.get("attachments") else "")
                    qatorlar.append(("assistant" if str(m.get("from", {}).get("id")) in mening else "user", t))
                xabarlar = birlashtir(qatorlar)
                if not xabarlar:
                    continue
                link = f"instagram.com/{username}" if username else igsid
                toza = await yadro.javob("ig", kalit, username, username, link, xabarlar)
                if toza and not pauzada(kalit):
                    yuborilgan[igsid] = (toza, time.time())
                    await asyncio.to_thread(instagram.yubor, igsid, toza)
            holat_fayl.write_text(json.dumps(holat), encoding="utf-8")
        except instagram.XatoIG as e:
            log.error("Instagram xatosi: %s", e)
        except Exception:
            log.exception("Instagram xatosi")
        await asyncio.sleep(IG_ORALIQ)


# ------------------------------------------------------------------ WhatsApp (webhook + tunnel)
async def whatsapp_kanal(yadro):
    import tunnel as tun
    loop = asyncio.get_running_loop()
    vazifalar = {}

    async def javob_ber(wa_id, ism):
        try:
            await asyncio.sleep(KUTISH)
            kalit = f"wa:{wa_id}"
            if pauzada(kalit):
                return
            s = whatsapp.suhbatlar_yukla().get(wa_id, {})
            xabarlar = birlashtir([(x["role"], x["content"]) for x in s.get("xabarlar", [])])
            if not xabarlar:
                return
            toza = await yadro.javob("wa", kalit, ism or s.get("ism", ""), "", f"+{wa_id}", xabarlar)
            if toza and not pauzada(kalit):
                await asyncio.to_thread(whatsapp.matn_yubor, wa_id, toza)
                whatsapp.suhbatga_qosh(wa_id, "assistant", toza, int(time.time()))
        except asyncio.CancelledError:
            pass
        except Exception:
            log.exception("WhatsApp xatosi (%s)", wa_id)

    def keldi(wa_id, ism, matn, mid, vaqt):
        whatsapp.suhbatga_qosh(wa_id, "user", matn, vaqt, ism)
        whatsapp.oqildi(mid)
        if pauzada(f"wa:{wa_id}") or time.time() - vaqt > 600:
            return
        if wa_id in vazifalar and not vazifalar[wa_id].done():
            vazifalar[wa_id].cancel()
        vazifalar[wa_id] = asyncio.create_task(javob_ber(wa_id, ism))

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):  # Meta webhook tekshiruvi
            from urllib.parse import parse_qs, urlparse
            q = parse_qs(urlparse(self.path).query)
            if q.get("hub.mode", [""])[0] == "subscribe" and q.get("hub.verify_token", [""])[0] == whatsapp.verify_token():
                b = q.get("hub.challenge", [""])[0].encode()
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b)
            else:
                self.send_response(403)
                self.end_headers()

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            self.send_response(200)
            self.end_headers()
            if not whatsapp.imzo_togri(body, self.headers.get("X-Hub-Signature-256", "")):
                log.warning("WhatsApp: imzosi noto'g'ri so'rov rad etildi")
                return
            try:
                for x in whatsapp.xabarlarni_ajrat(json.loads(body)):
                    loop.call_soon_threadsafe(keldi, *x)
            except Exception:
                log.exception("WhatsApp webhook xatosi")

    server = ThreadingHTTPServer(("127.0.0.1", WA_PORT), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    t = tun.Tunnel(WA_PORT)
    try:
        url = await asyncio.to_thread(t.boshla)
        await asyncio.to_thread(whatsapp.webhook_ula, url)
        info = await asyncio.to_thread(whatsapp.raqam_info)
        log.info("💬 WhatsApp ulandi: %s (%s)", info.get("display_phone_number"), info.get("verified_name"))

        async def yubor(kalit, matn):
            wa_id = kalit.split(":", 1)[1]
            await asyncio.to_thread(whatsapp.matn_yubor, wa_id, matn)
            whatsapp.suhbatga_qosh(wa_id, "assistant", matn, int(time.time()))
        yadro.yuboruvchi["wa"] = yubor
    except Exception as e:
        log.error("❗ WhatsApp ulanmadi: %s", e)
        t.toxtat()
        server.shutdown()
        return
    try:
        while True:
            await asyncio.sleep(3600)
    finally:
        t.toxtat()
        server.shutdown()


# ------------------------------------------------------------------ asosiy
async def main():
    yadro = Yadro()
    vazifalar = []
    kanallar = []
    if tg.ulangan():
        vazifalar.append(telegram_kanal(yadro))
        kanallar.append("Telegram")
    if instagram.ulangan():
        vazifalar.append(instagram_kanal(yadro))
        kanallar.append("Instagram")
    if whatsapp.ulangan():
        vazifalar.append(whatsapp_kanal(yadro))
        kanallar.append("WhatsApp")
    if not vazifalar:
        raise SystemExit("❗ Hech bir tarmoq ulanmagan. Claude Code'da /sozlash ni bering.")
    if REJIM == "api" and not ai.qaysi_yol():
        raise SystemExit("❗ API rejimi tanlangan, lekin Claude API kaliti yo'q. /sozlash orqali kiriting.")
    log.info("✅ Kuzatuvchi ishga tushdi: %s. Javob yozadi: %s", ", ".join(kanallar),
             "Claude Code (sessiya ichida)" if REJIM == "claude" else "Claude API (24/7)")

    async def yurak():
        while True:
            config.HOLAT.write_text(json.dumps({"pid": os.getpid(), "vaqt": time.time(), "kanallar": kanallar,
                                                "rejim": REJIM}), encoding="utf-8")
            await asyncio.sleep(10)

    await asyncio.gather(yurak(), yadro.chiqish_tsikl(), *vazifalar)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log.info("To'xtatildi.")
