"""Mijozlar hisoboti: kim yozdi, kim qiziqdi, qancha buyurtma.

  python agent/hisobot.py          # bugungi va umumiy
"""
import csv
from collections import Counter
from datetime import datetime

import config


def mijozlar_yukla():
    if not config.MIJOZLAR.exists():
        return {}
    with open(config.MIJOZLAR, encoding="utf-8-sig", newline="") as f:
        return {r["chat_id"]: r for r in csv.DictReader(f)}


def main():
    d = list(mijozlar_yukla().values())
    if not d:
        print("📭 Hali mijoz yozmagan. AI sotuvchi yoqilganmi? (python agent/boshqaruv.py holat)")
        return
    bugun = datetime.now().strftime("%Y-%m-%d")
    bugungi = [r for r in d if (r.get("oxirgi") or "").startswith(bugun)]
    yangi_bugun = [r for r in d if (r.get("birinchi") or "").startswith(bugun)]
    hol = Counter(r.get("holat") or "yangi" for r in d)
    print(f"📊 HISOBOT ({bugun})")
    print(f"Bugun yozganlar: {len(bugungi)} (shundan yangi: {len(yangi_bugun)})")
    print(f"Jami mijozlar: {len(d)}")
    kan = Counter(r.get("kanal") or "tg" for r in d)
    print(f"  ✈️ Telegram: {kan['tg']}   📸 Instagram: {kan['ig']}   💬 WhatsApp: {kan['wa']}")
    print(f"  🆕 yangi: {hol['yangi']}   🔥 qiziqdi: {hol['qiziqdi']}   ✅ buyurtma: {hol['buyurtma']}   ❌ rad: {hol['rad']}")
    if d:
        print(f"Konversiya: {hol['buyurtma'] / len(d) * 100:.0f}%")
    buy = [r for r in d if r.get("holat") == "buyurtma"]
    if buy:
        print("\n📦 Buyurtmalar:")
        for r in sorted(buy, key=lambda r: r.get("oxirgi") or "", reverse=True)[:15]:
            u = f"@{r['username']}" if r.get("username") else r["chat_id"].replace("wa:", "+")
            print(f"  {r.get('oxirgi')}  {r.get('ism')} ({u}): {r.get('buyurtma') or '-'}")
    qiz = [r for r in d if r.get("holat") == "qiziqdi"]
    if qiz:
        print("\n🔥 Qiziqqan, lekin hali olmaganlar (follow-up qiling):")
        for r in sorted(qiz, key=lambda r: r.get("oxirgi") or "", reverse=True)[:10]:
            u = f"@{r['username']}" if r.get("username") else r["chat_id"]
            print(f"  {r.get('oxirgi')}  {r.get('ism')} ({u}): \"{(r.get('oxirgi_xabar') or '')[:60]}\"")


if __name__ == "__main__":
    main()
