---
description: Agentlarni o'rnatish va akkauntlarni ulash (Telegram, kanal, Claude)
---

Foydalanuvchiga agentlarni o'rnatib, akkauntlarini ulab ber. O'zbek tilida, sodda gapir. Har qadamdan keyin qisqa xabar ber.

## 1. Kerakli dasturlar
1. `python --version` (yoki `python3 --version`) bilan tekshir: kamida 3.10 bo'lishi kerak. Yo'q bo'lsa, o'rnat (Windows: `winget install -e --id Python.Python.3.12`, Mac: `brew install python`) va foydalanuvchiga nima qilayotganingni ayt.
2. `python -m pip install -r requirements.txt` ni ishga tushir.
3. `cloudflared --version` bilan tekshir (WhatsApp uchun kerak). Yo'q bo'lsa, o'rnat: Windows `winget install -e --id Cloudflare.cloudflared`, Mac `brew install cloudflared`.
4. Foydalanuvchiga ayt: *"✅ Kerakli dasturlar o'rnatildi."*

## 2. Sozlash oynasi
1. `python agent/sozlash_oynasi.py` ni **fonda** (run_in_background) ishga tushir. U brauzerda oyna ochadi.
2. Foydalanuvchiga qadamba-qadam ayt:

```
🌐 Brauzeringizda sozlash oynasi ochildi. Endi o'zingiz kiritasiz:

1️⃣ Telegram akkaunt
   • my.telegram.org saytiga kiring (telefon raqamingiz bilan, kod Telegram'ga keladi)
   • "API development tools" bo'limini oching va istalgan nom bilan ilova yarating
   • api_id va api_hash ni oynaga ko'chiring, telefon raqamingizni yozing
   • Telegram'ga kelgan kodni kiriting (ikki bosqichli parolingiz bo'lsa, uni ham)

2️⃣ Telegram kanal: videolar joylanadigan kanal manzili (@kanal)

3️⃣ Claude: kalitni bo'sh qoldirib "Saqlash"ni bosing. Mijozlarga men (Claude) obunangiz orqali javob yozaman

4️⃣ Instagram: Meta ilovasi orqali token (oynada qadamlar yozilgan)

5️⃣ WhatsApp: WhatsApp Business API ma'lumotlari (oynada qadamlar yozilgan)

Qaysi tarmoqlaringiz bo'lsa, o'shalarini ulang: hammasi shart emas.
Tugatgach, oynadagi "✅ Tayyor" tugmasini bosing va menga "tayyor" deb yozing.
```

Instagram yoki WhatsApp qadamlarida qiynalsa, ekranda nima ko'rayotganini so'ra va keyingi tugmani aniq ayt (Meta saytlari inglizcha bo'ladi: tugma nomlarini inglizcha yoz, ma'nosini o'zbekcha tushuntir).

3. Kalit, kod yoki parolni chatga yozma va chatda so'rama. Foydalanuvchi muammoga duch kelsa (masalan, my.telegram.org kod yubormasa), yechimini tushuntir.
4. Foydalanuvchi "tayyor" desa yoki fondagi jarayon `SOZLASH TUGADI` deb yozsa, keyingi qadamga o't. Oyna hali ochiq bo'lsa, jarayonni to'xtat.

## 3. Biznes ma'lumotlari
`biznes.md` yo'q bo'lsa, `.claude/commands/biznes.md` dagi suhbatni o'tkaz.

## 4. Yakun
Qisqa xulosa ber:
```
🎉 Hammasi tayyor!
🎬 Video: "krossovka haqida video qil" deb yozing
🤝 Sotuvchi: "sotuvchini yoq" deb yozing
📊 Hisobot: "hisobot" deb yozing
```
Keyin birinchi videoni hoziroq yasashni taklif qil.
