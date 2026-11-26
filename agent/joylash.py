"""Tayyor videoni ijtimoiy tarmoqlarga joylaydi.

Ishlatish:
  python agent/joylash.py VIDEO.mp4 --sinov                  # avval o'zingizga (Telegram "Saqlangan xabarlar")
  python agent/joylash.py VIDEO.mp4                          # ulangan hamma tarmoqqa
  python agent/joylash.py VIDEO.mp4 --joy telegram,instagram  # faqat tanlanganlarga
  python agent/joylash.py VIDEO.mp4 --wa-ruyxat              # WhatsApp'da kimlarga borishini ko'rsatadi (yubormaydi)

Tarmoqlar:
  telegram  - TG_KANAL kanaliga post (shaxsiy akkaunt orqali)
  instagram - Reels
  whatsapp  - so'nggi 24 soatda sizga yozgan mijozlarga video xabar (WhatsApp qoidasi:
              boshqalarga faqat Meta tasdiqlagan shablon bilan yozish mumkin)
Matn: VIDEO.txt (video yonida) yoki --matn "...".
"""
import argparse
import asyncio
import re
import subprocess
import tempfile
import time
from pathlib import Path

import config
import instagram
import tg
import whatsapp


def video_info(fayl):
    from video_yasash import ffmpeg, davomiylik
    r = subprocess.run([ffmpeg(), "-i", str(fayl)], capture_output=True, text=True, encoding="utf-8", errors="ignore")
    m = re.search(r"Video:.*?(\d{3,4})x(\d{3,4})", r.stderr)
    w, h = (int(m[1]), int(m[2])) if m else (1080, 1920)
    thumb = Path(tempfile.gettempdir()) / (Path(fayl).stem + "_thumb.jpg")
    subprocess.run([ffmpeg(), "-y", "-loglevel", "error", "-ss", "1.2", "-i", str(fayl), "-frames:v", "1",
                    "-vf", "scale=320:-1", str(thumb)])
    return round(davomiylik(fayl)), w, h, (thumb if thumb.exists() else None)


async def telegram_joyla(fayl, kimga, matn):
    from telethon.tl.types import DocumentAttributeVideo
    dur, w, h, thumb = video_info(fayl)
    async with tg.mijoz() as c:
        ent = await c.get_entity(kimga)
        msg = await c.send_file(
            ent, str(fayl), caption=(matn or "")[:1024], thumb=str(thumb) if thumb else None,
            supports_streaming=True,
            attributes=[DocumentAttributeVideo(duration=dur, w=w, h=h, supports_streaming=True)],
        )
        user = getattr(ent, "username", None)
        return f"https://t.me/{user}/{msg.id}" if user and kimga != "me" else ""


def wa_qabul_qiluvchilar():
    """So'nggi 24 soatda o'zi yozgan mijozlar (WhatsApp bepul xizmat oynasi)."""
    hozir = time.time()
    out = []
    for wa_id, s in whatsapp.suhbatlar_yukla().items():
        oxirgi_user = max((x["t"] for x in s.get("xabarlar", []) if x["role"] == "user"), default=0)
        if hozir - oxirgi_user < 23.5 * 3600:
            out.append((wa_id, s.get("ism", "")))
    return out


def main():
    a = argparse.ArgumentParser()
    a.add_argument("video")
    a.add_argument("--joy", default="", help="telegram,instagram,whatsapp (bo'sh = ulangan hammasi)")
    a.add_argument("--kanal", default="")
    a.add_argument("--matn", default=None)
    a.add_argument("--sinov", action="store_true", help="Faqat o'zingizga (Telegram Saqlangan xabarlar)")
    a.add_argument("--wa-ruyxat", action="store_true", help="WhatsApp qabul qiluvchilarni ko'rsatish")
    x = a.parse_args()

    fayl = Path(x.video)
    if not fayl.exists() or fayl.suffix.lower() != ".mp4":
        raise SystemExit(f"❗ mp4 video topilmadi: {fayl}")
    matn = x.matn
    if matn is None:
        t = fayl.with_suffix(".txt")
        matn = t.read_text(encoding="utf-8") if t.exists() else ""

    if x.wa_ruyxat:
        r = wa_qabul_qiluvchilar()
        print(f"💬 WhatsApp: {len(r)} ta mijozga boradi (so'nggi 24 soatda yozganlar):")
        for wa_id, ism in r:
            print(f"   +{wa_id}  {ism}")
        return

    if x.sinov:
        print("📤 Sinov: o'zingizga yuborilmoqda...")
        asyncio.run(telegram_joyla(fayl, "me", matn))
        print("✅ JOYLANDI (sinov): Telegram'dagi 'Saqlangan xabarlar' bo'limini oching.")
        return

    ulangan = {"telegram": tg.ulangan() and bool(x.kanal or config.env("TG_KANAL")),
               "instagram": instagram.ulangan(), "whatsapp": whatsapp.ulangan()}
    tanlov = [s.strip() for s in x.joy.split(",") if s.strip()] or [k for k, v in ulangan.items() if v]
    if not tanlov:
        raise SystemExit("❗ Hech bir tarmoq ulanmagan. Claude Code'da /sozlash ni bering.")

    natija = {}
    for joy in tanlov:
        try:
            if not ulangan.get(joy):
                natija[joy] = "❌ ulanmagan (/sozlash)"
                continue
            if joy == "telegram":
                print("📤 Telegram kanalga yuklanmoqda...")
                kanal = x.kanal or config.env("TG_KANAL")
                h = asyncio.run(telegram_joyla(fayl, kanal, matn))
                natija[joy] = f"✅ {kanal} {h}".strip()
            elif joy == "instagram":
                print("📤 Instagram Reels...")
                h = instagram.reels_joyla(fayl, matn)
                natija[joy] = f"✅ Reels joylandi {h}".strip()
            elif joy == "whatsapp":
                odamlar = wa_qabul_qiluvchilar()
                if not odamlar:
                    natija[joy] = "⚪ so'nggi 24 soatda yozgan mijoz yo'q, hech kimga yuborilmadi"
                    continue
                print(f"📤 WhatsApp: {len(odamlar)} ta mijozga yuborilmoqda...")
                mid = whatsapp.video_yukla(fayl)
                ok = 0
                for wa_id, _ in odamlar:
                    try:
                        whatsapp.video_yubor(wa_id, mid, matn)
                        ok += 1
                        time.sleep(1)
                    except whatsapp.XatoWA as e:
                        print(f"   ⚠️ +{wa_id}: {e}")
                natija[joy] = f"✅ {ok} ta mijozga yuborildi"
        except (instagram.XatoIG, whatsapp.XatoWA) as e:
            natija[joy] = f"❌ {e}"
        except SystemExit as e:
            natija[joy] = f"❌ {e}"
        except Exception as e:
            natija[joy] = f"❌ {type(e).__name__}: {e}"

    print("\nNATIJA:")
    for k, v in natija.items():
        print(f"  {k.capitalize()}: {v}")


if __name__ == "__main__":
    main()
