# 🚀 Sotuv Agentlari: Claude Code uchun 2 ta AI agent

| | Agent | Nima qiladi |
|---|---|---|
| 🎬 | **Video agent** | Istalgan mavzuda sotuv videosi yasaydi: 9:16, **o'zbekcha ovoz**, subtitr, animatsiya va musiqa bilan, mp4 formatda. Keyin **Telegram kanal, Instagram Reels va WhatsApp**'ga joylaydi |
| 🤝 | **AI sotuvchi** | **Shaxsiy Telegram akkaunt, Instagram direkt va WhatsApp**'ga ulanadi va yozgan mijozlar bilan gaplashib sotadi. Buyurtma tushsa, sizga xabar beradi |

**Hammasi Claude ichida:** videoni ham, mijozlarga javobni ham Claude Code'ning o'zi, sizning obunangiz orqali yozadi. Siz buni Claude oynasida jonli ko'rib turasiz. Alohida API kalit shart emas.

Ulanishlar rasmiy API orqali ishlaydi (Telegram API, Instagram API, WhatsApp Business API), shuning uchun akkauntlar bloklanmaydi.

---

## ⚡ O'rnatish (1 daqiqa)

**Kerak:** kompyuter (Windows yoki Mac), [Claude Code](https://claude.com/claude-code) (Claude Pro yoki undan yuqori obuna), Telegram akkaunt. Ixtiyoriy: Instagram Professional akkaunt, WhatsApp Business API raqami.

Claude Code'ni oching va shunchaki yozing:

```
https://github.com/nurbek10y-droid/sotuv-agentlari ni o'rnat
```

Claude hammasini o'zi qiladi. Siz faqat ochilgan oynaga **o'z ma'lumotlaringizni** (Telegram kodi va boshqalar) kiritasiz.

---

## 💬 Ishlatish

Claude Code'da shu papkani ochib, oddiy so'z bilan yozing:

| Yozasiz | Natija |
|---|---|
| `krossovka haqida video qil, 350 ming` | 🎬 Ovozli video tayyor bo'ladi va kanalga joylanadi |
| `sotuvchini yoq` | 🤝 AI sotuvchi mijozlarga javob bera boshlaydi |
| `hisobot` | 📊 Kim yozdi, kim qiziqdi, nechta buyurtma |
| `narxlarni o'zgartir` | ✏️ Sotuvchi yangi narx bilan ishlaydi |

## 🔐 Xavfsizlik
- Kalit, kod va parollar **faqat sizning kompyuteringizda** saqlanadi (`.env`, `.mahalliy/`) va GitHub'ga hech qachon chiqmaydi.
- AI sotuvchi **hech kimga birinchi bo'lib yozmaydi**, faqat sizga yozganlarga javob beradi. Kontaktlaringizga (do'st, oila) yozmaydi.
- Siz o'zingiz biror chatga yozsangiz, agent o'sha chatda 12 soat jim turadi.

---

## 🤖 Claude Code uchun o'rnatish ko'rsatmasi

> Bu bo'lim Claude uchun. Foydalanuvchi "o'rnat" desa, shu qadamlarni bajar.

1. Repo'ni foydalanuvchining hujjatlar papkasiga klonla: `git clone https://github.com/nurbek10y-droid/sotuv-agentlari` (Windows: `%USERPROFILE%\Documents\sotuv-agentlari`, Mac: `~/Documents/sotuv-agentlari`). `git` bo'lmasa, avval o'rnat (Windows: `winget install -e --id Git.Git`, Mac: `xcode-select --install`).
2. Klonlangan papkadagi `CLAUDE.md` va `.claude/commands/sozlash.md` ni o'qi va `sozlash.md` dagi qadamlarni bajar (Python, kutubxonalar, sozlash oynasi, biznes ma'lumotlari).
3. Oxirida foydalanuvchiga ayt: *"Keyingi safar Claude Code'da `sotuv-agentlari` papkasini oching. Shunda buyruqlar ishlaydi."*
