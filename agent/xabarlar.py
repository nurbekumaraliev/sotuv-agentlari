"""Claude Code sessiyasi uchun: mijozlar xabarini o'qish va javob yuborish (AI sotuvchi "Claude ichida" rejimi).

  python agent/xabarlar.py kut [--soniya 540]     # yangi xabar kelguncha kutadi va ko'rsatadi
  python agent/xabarlar.py royxat                  # hozir javob kutayotganlar
  python agent/xabarlar.py javob ID --matn "..." [--holat qiziqdi] [--buyurtma "..."] [--odam]
  python agent/xabarlar.py otkaz ID                # javobsiz o'tkazib yuborish

Fondagi kuzatuvchi ishlab turishi kerak: python agent/boshqaruv.py start
"""
import argparse
import json
import sys
import time

import config

NAVBAT = config.DATA / "navbat"
CHIQISH = config.DATA / "chiqish"
NATIJA = config.DATA / "natija"
BELGI = {"tg": "✈️ Telegram", "ig": "📸 Instagram", "wa": "💬 WhatsApp"}


def kuzatuvchi_ishlayaptimi():
    try:
        h = json.loads(config.HOLAT.read_text(encoding="utf-8"))
        return time.time() - h["vaqt"] < 40
    except Exception:
        return False


def navbat():
    out = []
    for f in sorted(NAVBAT.glob("*.json"), key=lambda p: p.stat().st_mtime) if NAVBAT.exists() else []:
        try:
            out.append(json.loads(f.read_text(encoding="utf-8")))
        except Exception:
            pass
    return out


def korsat(items):
    for it in items:
        nom = it["ism"] or it["username"] or it["kalit"]
        print(f"\n━━━ ID: {it['id']} | {BELGI.get(it['kanal'], it['kanal'])} | {nom} ({it['link']}) ━━━")
        for m in it["xabarlar"][-10:]:
            kim = "👤 MIJOZ" if m["role"] == "user" else "🤖 SIZ"
            print(f"{kim}: {m['content']}")
    print(f"\n👉 {len(items)} ta mijoz javob kutyapti.")


def main():
    a = argparse.ArgumentParser()
    a.add_argument("buyruq", choices=["kut", "royxat", "javob", "otkaz"])
    a.add_argument("id", nargs="?")
    a.add_argument("--matn", default="")
    a.add_argument("--matn-fayl", default="", help="Javob matni yozilgan fayl (o' g' belgilari uchun eng ishonchli)")
    a.add_argument("--holat", default="", choices=["", "yangi", "qiziqdi", "buyurtma", "rad"])
    a.add_argument("--buyurtma", default="")
    a.add_argument("--odam", action="store_true")
    a.add_argument("--soniya", type=int, default=540)
    x = a.parse_args()

    for _ in range(15):  # endigina yoqilgan bo'lsa, biroz kutadi
        if kuzatuvchi_ishlayaptimi():
            break
        time.sleep(1)
    else:
        print("❗ Kuzatuvchi ishlamayapti. Avval: python agent/boshqaruv.py start")
        sys.exit(1)

    if x.buyruq == "royxat":
        items = navbat()
        korsat(items) if items else print("📭 Javob kutayotgan mijoz yo'q.")
        return

    if x.buyruq == "kut":
        tugash = time.time() + x.soniya
        while time.time() < tugash:
            items = navbat()
            if items:
                time.sleep(1.5)  # mijoz ketma-ket yozayotgan bo'lsa, oxirigacha yig'ilsin
                korsat(navbat())
                return
            if not kuzatuvchi_ishlayaptimi():
                print("❗ Kuzatuvchi to'xtab qoldi. Qayta yoqing: python agent/boshqaruv.py start")
                sys.exit(1)
            time.sleep(2)
        print("⏳ Hozircha yangi xabar yo'q. (Yana kutish uchun shu buyruqni qayta ishga tushiring.)")
        return

    if not x.id:
        sys.exit("ID kerak.")
    if not (NAVBAT / f"{x.id}.json").exists():
        sys.exit(f"❗ {x.id} navbatda yo'q (allaqachon javob berilgan yoki noto'g'ri ID).")
    if x.buyruq == "otkaz":
        (NAVBAT / f"{x.id}.json").unlink(missing_ok=True)
        print("⏭  O'tkazib yuborildi.")
        return

    if x.matn_fayl:
        from pathlib import Path
        x.matn = Path(x.matn_fayl).read_text(encoding="utf-8-sig")
        Path(x.matn_fayl).unlink(missing_ok=True)
    if not x.matn.strip() and not x.odam:
        sys.exit("❗ --matn bo'sh. Javob matnini yozing (yoki --odam).")
    CHIQISH.mkdir(exist_ok=True)
    NATIJA.mkdir(exist_ok=True)
    (NATIJA / f"{x.id}.json").unlink(missing_ok=True)
    (CHIQISH / f"{x.id}.json").write_text(json.dumps({
        "id": x.id, "matn": x.matn, "holat": x.holat or None, "buyurtma": x.buyurtma or None, "odam": x.odam},
        ensure_ascii=False), encoding="utf-8")
    for _ in range(60):
        f = NATIJA / f"{x.id}.json"
        if f.exists():
            n = json.loads(f.read_text(encoding="utf-8"))
            f.unlink(missing_ok=True)
            if n.get("ok"):
                print("✅ Yuborildi." + (" 🔔 Egasiga buyurtma haqida xabar ketdi." if x.holat == "buyurtma" else "")
                      + (" 🙋 Egasiga xabar ketdi, chat pauzada." if x.odam else ""))
            else:
                print(f"❗ Yuborilmadi: {n.get('xato')}")
            return
        time.sleep(0.5)
    print("❗ 30 soniyada javob bo'lmadi. Kuzatuvchi logini tekshiring: python agent/boshqaruv.py log")


if __name__ == "__main__":
    main()
