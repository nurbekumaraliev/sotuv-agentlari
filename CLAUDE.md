# Sotuv Agentlari: Claude Code uchun ko'rsatma

Bu loyiha o'quvchiga 2 ta agent beradi:
1. **🎬 Video agent**: istalgan mavzuda sotuv videosi yasaydi (9:16, o'zbekcha ovoz, subtitr, musiqa, mp4) va **Telegram kanal, Instagram Reels, WhatsApp**ga joylaydi.
2. **🤝 AI sotuvchi**: **shaxsiy Telegram akkaunt** (Telegram API), **Instagram direkt** va **WhatsApp**'ga ulanadi va yozgan mijozlar bilan gaplashib sotadi.

Barcha ulanishlar rasmiy API orqali: Telegram API, Instagram API (Meta), WhatsApp Cloud API (Meta). WhatsApp xabarlari internetdan kelishi uchun `cloudflared` bepul tunnel ishlatiladi.
WhatsApp cheklovi: Status yoki kanalga joylab bo'lmaydi (API yo'q). Video faqat so'nggi 24 soatda yozgan mijozlarga yuboriladi.

## ALIFBO: faqat kirill
- Foydalanuvchi (o'quvchi) bilan **FAQAT o'zbek KIRILL alifbosida** gaplash: "Видео тайёр!", "Сотувчи ишлаяпти". Sodda gapir: foydalanuvchi dasturchi emas.
- `.claude/commands/` dagi ko'rsatmalar va shablonlar lotinda yozilgan: ularni o'quvchiga ko'rsatganda **kirillga o'girib** ko'rsat. Buyruq, fayl nomi, havola va tugma nomlari (`Create App`, `Создать приложение`, `api_id`) o'zgarmaydi.
- Video ssenariysidagi `matn`, `ovoz`, `subtitr`, `qoshimcha` va `caption` ham kirillda yoziladi (o'quvchi lotin so'rasa, lotinda). Ovoz uchun dastur matnni o'zi lotinga o'giradi.
- `biznes.md` ham kirillda yoziladi.
- Mijozlarga yoziladigan javoblar: **mijoz qaysi alifboda yozsa, o'shanda** (kirill, lotin yoki rus).

## Foydalanuvchi so'zlari → nima qilish kerak

| Foydalanuvchi aytadi | Bajar |
|---|---|
| "o'rnat", "sozla", "ulash", "boshlash" | `.claude/commands/sozlash.md` |
| "biznesim haqida", "mahsulotlarim", "narxlarni o'zgartir" | `.claude/commands/biznes.md` |
| "video qil", "reels", "... haqida video", "kanalga joyla" | `.claude/commands/video.md` (avval biznes va video haqida savol beradi) |
| "sotuvchini yoq / o'chir", "ishlayaptimi?" | `.claude/commands/sotuvchi.md` |
| "hisobot", "kim yozdi", "buyurtmalar" | `.claude/commands/hisobot.md` |

## Buzilmaydigan qoidalar

- **Kalit, parol, kodlarni chatda so'rama.** Ular faqat sozlash oynasiga kiritiladi (`python agent/sozlash_oynasi.py`). Agar foydalanuvchi baribir chatga yozib yuborsa, uni takrorlama va oynaga kiritishini so'ra.
- `.env` va `.mahalliy/telegram_sessiya.txt` ni **hech qachon o'qima, ko'rsatma, git'ga qo'shma**: ular akkauntlarning kaliti. (`.mahalliy/javob.txt` ga sotuvchi javobini yozish mumkin.)
- AI sotuvchining miyasi **shu Claude Code sessiyasi**: `/sotuvchi` siklida mijozlarga javobni sen yozasan (`agent/xabarlar.py`). 24/7 rejim (API kalit) ixtiyoriy.
- Sotuvchi agent **hech kimga birinchi bo'lib yozmaydi**: faqat kelgan xabarlarga javob beradi. Ommaviy xabar tarqatish funksiyasini qo'shma, aks holda Telegram akkauntni bloklaydi.
- Kanalga joylashdan oldin **har doim foydalanuvchidan ruxsat so'ra** va avval `--sinov` bilan o'ziga yuborishni taklif qil.
- Video va sotuv matnlarida soxta raqam, soxta sharh, soxta chegirma va daromad kafolati yo'q. Faqat `biznes.md` dagi faktlar ishlatiladi.

## Fayllar

```
agent/sozlash_oynasi.py   brauzerda sozlash oynasi (Telegram, kanal, Claude, Instagram, WhatsApp)
agent/video_yasash.py     ssenariy.json -> mp4
agent/joylash.py          mp4 -> Telegram kanal, Instagram Reels, WhatsApp (yoki --sinov o'ziga)
agent/sotuvchi.py         kuzatuvchi: Telegram + Instagram + WhatsApp xabarlarini qabul qiladi va yuboradi
agent/xabarlar.py         Claude sessiyasi uchun: kut | royxat | javob | otkaz
agent/instagram.py        Instagram API (Reels, direkt)
agent/whatsapp.py         WhatsApp Cloud API
agent/tunnel.py           cloudflared tunnel (WhatsApp webhook uchun)
agent/boshqaruv.py        sotuvchini start | stop | holat | log
agent/hisobot.py          mijozlar va buyurtmalar hisoboti
biznes.md                 biznes ma'lumotlari (sotuvchi va video shu yerdan oladi)
videolar/                 tayyor videolar va ssenariylar
.env, .mahalliy/          maxfiy: kalitlar, sessiya, mijozlar ro'yxati (git'ga chiqmaydi)
```

Skriptlarni loyiha papkasidan ishga tushir: `python agent/...`. Windows'da `python`, Mac'da `python3` bo'lishi mumkin.
