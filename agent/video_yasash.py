"""Sotuv videosi yasaydi: 9:16, o'zbekcha ovoz, animatsiyali matn, subtitr, musiqa -> mp4.

Ishlatish:  python agent/video_yasash.py ssenariy.json
Ssenariy formati CLAUDE.md va .claude/commands/video.md da yozilgan.
"""
import asyncio
import json
import math
import re
import subprocess
import sys
import tempfile
import wave
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import config

W, H, FPS = 1080, 1920, 30
DARK = (17, 17, 17)
OVOZLAR = {
    ("uz", "erkak"): "uz-UZ-SardorNeural", ("uz", "ayol"): "uz-UZ-MadinaNeural",
    ("ru", "erkak"): "ru-RU-DmitryNeural", ("ru", "ayol"): "ru-RU-SvetlanaNeural",
}


# ------------------------------------------------------------------ yordamchilar
def ffmpeg():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def hex_rgb(h, default):
    h = str(h or "").strip().lstrip("#")
    if re.fullmatch(r"[0-9a-fA-F]{6}", h):
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    if re.fullmatch(r"[0-9a-fA-F]{3}", h):
        return tuple(int(c * 2, 16) for c in h)
    return default


KIRILL = {"а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j", "з": "z", "и": "i",
          "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t",
          "у": "u", "ф": "f", "х": "x", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "'", "ы": "i", "ь": "",
          "э": "e", "ю": "yu", "я": "ya", "ў": "o'", "қ": "q", "ғ": "g'", "ҳ": "h"}
UNLI = set("аеёиоуэюяўАЕЁИОУЭЮЯЎ")


def lotinla(matn):
    """O'zbek kirill -> lotin (faqat ovoz uchun: o'zbekcha TTS kirillni o'qimaydi)."""
    out, oldingi = [], ""
    for ch in str(matn):
        kichik = ch.lower()
        if kichik in KIRILL:
            if kichik == "е" and (not oldingi.isalpha() or oldingi in UNLI or oldingi in "ъьЪЬ"):
                t = "ye"
            else:
                t = KIRILL[kichik]
            if ch != kichik and t:
                t = t[0].upper() + t[1:]
            out.append(t)
        else:
            out.append(ch)
        oldingi = ch
    return "".join(out)


def clamp(v, a=0.0, b=1.0):
    return max(a, min(b, v))


def ease_out(p):
    return 1 - (1 - p) ** 3


def ease_back(p):
    c1 = 1.70158
    return 1 + (c1 + 1) * (p - 1) ** 3 + c1 * (p - 1) ** 2


SHRIFTLAR = [
    "C:/Windows/Fonts/seguibl.ttf", "C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf",
    "/System/Library/Fonts/Supplemental/Arial Black.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]
SHRIFT_ORTA = [
    "C:/Windows/Fonts/seguisb.ttf", "C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]
_fcache = {}


def shrift(size, qalin=True):
    k = (size, qalin)
    if k not in _fcache:
        for p in (SHRIFTLAR if qalin else SHRIFT_ORTA):
            if Path(p).exists():
                _fcache[k] = ImageFont.truetype(p, size)
                break
        else:
            _fcache[k] = ImageFont.load_default(size)
    return _fcache[k]


def emoji_rasm(ch, size):
    """Rangli emoji (Windows: Segoe UI Emoji, Mac: Apple Color Emoji, Linux: Noto)."""
    if not ch:
        return None
    for path, native in [("C:/Windows/Fonts/seguiemj.ttf", 200),
                         ("/System/Library/Fonts/Apple Color Emoji.ttc", 160),
                         ("/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf", 109)]:
        if not Path(path).exists():
            continue
        try:
            f = ImageFont.truetype(path, native)
            im = Image.new("RGBA", (native * 3, native * 2), (0, 0, 0, 0))
            ImageDraw.Draw(im).text((native // 2, native // 3), ch, font=f, embedded_color=True)
            bb = im.getbbox()
            if not bb:
                continue
            im = im.crop(bb)
            k = size / max(im.size)
            return im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.LANCZOS)
        except Exception:
            continue
    return None


def soya(img, r=10, alfa=140, dx=0, dy=8):
    """Rasm ostiga yumshoq soya qo'shadi."""
    pad = r * 3
    out = Image.new("RGBA", (img.width + pad * 2, img.height + pad * 2), (0, 0, 0, 0))
    a = img.getchannel("A").point(lambda v: v * alfa // 255)
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    sh.putalpha(a)
    out.alpha_composite(sh, (pad + dx, pad + dy))
    out = out.filter(ImageFilter.GaussianBlur(r))
    out.alpha_composite(img, (pad, pad))
    return out


def sozlar(matn):
    """*yulduzcha* ichidagi so'zlar ajratib ko'rsatiladi."""
    out, hl, cur, cur_hl = [], False, "", False
    for ch in str(matn or ""):
        if ch == "*":
            hl = not hl
            continue
        if ch.isspace():
            if cur:
                out.append((cur, cur_hl))
                cur = ""
            continue
        if not cur:
            cur_hl = hl
        cur += ch
    if cur:
        out.append((cur, cur_hl))
    return out


def qator_bol(matn, f, max_w):
    q, cur = [], ""
    for w in str(matn).split():
        t = (cur + " " + w).strip()
        if cur and f.getlength(t) > max_w:
            q.append(cur)
            cur = w
        else:
            cur = t
    if cur:
        q.append(cur)
    return q


# ------------------------------------------------------------------ sahna tayyorlash
class Sahna:
    def __init__(self, d, rang, aloqa):
        self.turi = d.get("turi", "foyda")
        self.matn = d.get("matn", "")
        self.ovoz_matn = d.get("ovoz", "") or self.matn.replace("*", "")
        self.subtitr = d.get("subtitr", self.ovoz_matn)
        self.qoshimcha = d.get("qoshimcha") or (aloqa if self.turi == "cta" else "")
        self.rang = rang
        self.emoji = emoji_rasm(d.get("emoji", ""), 300)
        self.boshi = 0.0
        self.davom = 2.5
        self.ovoz_fayl = None
        self._tayyorla()

    def _tayyorla(self):
        sz = sozlar(self.matn)
        max_w = W - 160
        maxq = 4 if self.emoji else 5
        for size in range(124, 50, -6):
            f = shrift(size)
            sp = f.getlength(" ")
            qatorlar, cur, cw = [[]], 0, 0
            juda_keng = False
            for w, hl in sz:
                ww = f.getlength(w) + (size * 0.36 if hl else 0)
                juda_keng |= ww > max_w
                if qatorlar[-1] and cw + sp + ww > max_w:
                    qatorlar.append([])
                    cw = 0
                cw += (sp if qatorlar[-1] else 0) + ww
                qatorlar[-1].append((w, hl, ww))
            if len(qatorlar) <= maxq and not juda_keng:
                break
        self.size, self.sp, self.qatorlar = size, sp, qatorlar
        asc, desc = f.getmetrics()
        lh = int(size * 1.22)
        self.sozlar = []  # (rasm, cx, cy)
        jami_h = lh * len(qatorlar)
        markaz = H * (0.50 if self.emoji else 0.42)
        y0 = markaz - jami_h / 2 + lh / 2
        for i, q in enumerate(qatorlar):
            qw = sum(x[2] for x in q) + sp * (len(q) - 1)
            x = (W - qw) / 2
            cy = y0 + i * lh
            for w, hl, ww in q:
                self.sozlar.append((self._soz_rasm(w, hl, f, size, asc + desc), x + ww / 2, cy))
                x += ww + sp
        self.matn_past = y0 + (len(qatorlar) - 1) * lh + lh / 2

        # qo'shimcha (CTA tugmasi yoki taklif)
        self.tugma = None
        if self.qoshimcha:
            f2 = shrift(64)
            tw = min(f2.getlength(self.qoshimcha), W - 300)
            im = Image.new("RGBA", (int(tw) + 120, 132), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            d.rounded_rectangle([0, 0, im.width - 1, im.height - 1], radius=66,
                                fill=self.rang["accent"] if self.turi == "cta" else (255, 255, 255))
            d.text((im.width / 2, im.height / 2 + 2), self.qoshimcha, font=f2, fill=DARK, anchor="mm")
            self.tugma = soya(im, r=14, alfa=120)

        # subtitr (ovoz matni)
        self.sub = None
        if self.subtitr:
            f3 = shrift(46, qalin=False)
            q = qator_bol(self.subtitr, f3, W - 220)[:3]
            lh3 = 60
            im = Image.new("RGBA", (W - 120, lh3 * len(q) + 44), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            d.rounded_rectangle([0, 0, im.width - 1, im.height - 1], radius=28, fill=(0, 0, 0, 120))
            for i, t in enumerate(q):
                d.text((im.width / 2, 22 + lh3 * i + lh3 / 2), t, font=f3, fill=(255, 255, 255, 240), anchor="mm")
            self.sub = im

    def _soz_rasm(self, w, hl, f, size, th):
        tw = f.getlength(w)
        if hl:
            px, py = int(size * 0.18), int(size * 0.10)
            im = Image.new("RGBA", (int(tw) + px * 2, th + py * 2), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            d.rounded_rectangle([0, 0, im.width - 1, im.height - 1], radius=int(size * 0.22), fill=self.rang["accent"])
            d.text((px, py), w, font=f, fill=DARK)
            return soya(im, r=12, alfa=110)
        im = Image.new("RGBA", (int(tw) + 4, th + 4), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((2, 2), w, font=f, fill=(255, 255, 255))
        return soya(im, r=10, alfa=170, dy=6)


# ------------------------------------------------------------------ fon
class Fon:
    def __init__(self, rang):
        self.c1 = np.array(rang["bg1"], dtype=np.float32)
        self.c2 = np.array(rang["bg2"], dtype=np.float32)
        acc = rang["accent"]
        sw, sh = 270, 480
        yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
        self.xx, self.yy = xx / sw - 0.5, yy / sh - 0.5
        self.blob_oq = self._blob(560, (255, 255, 255), 60)
        self.blob_acc = self._blob(560, acc, 80)
        r = np.sqrt((self.xx * 0.56) ** 2 + self.yy ** 2)
        v = np.clip((r - 0.25) / 0.45, 0, 1) * 130
        self.vinyetka = Image.fromarray(v.astype(np.uint8), "L").resize((W, H), Image.BILINEAR)
        self.qora = Image.new("RGB", (W, H), (0, 0, 0))

    @staticmethod
    def _blob(s, rgb, alfa):
        yy, xx = np.mgrid[0:s, 0:s].astype(np.float32)
        r = np.sqrt((xx - s / 2) ** 2 + (yy - s / 2) ** 2) / (s / 2)
        a = (np.clip(1 - r, 0, 1) ** 2 * alfa).astype(np.uint8)
        im = Image.new("RGB", (s, s), tuple(int(c) for c in rgb))
        return im, Image.fromarray(a, "L")

    def chiz(self, t, i):
        ang = t * 0.25 + i * 1.3
        c1, c2 = (self.c2, self.c1) if i % 2 else (self.c1, self.c2)
        k = self.xx * math.cos(ang) * 0.56 + self.yy * math.sin(ang)
        k = np.clip(k * 1.4 + 0.5, 0, 1)[..., None]
        arr = (c1 * (1 - k) + c2 * k).astype(np.uint8)
        im = Image.fromarray(arr, "RGB").resize((W, H), Image.BILINEAR)
        for j in range(5):
            bx = W * (0.5 + 0.45 * math.sin(t * 0.4 + j * 1.7))
            by = H * (0.5 + 0.45 * math.cos(t * 0.33 + j * 2.3))
            rgb, a = self.blob_acc if j % 2 else self.blob_oq
            im.paste(rgb, (int(bx - 280), int(by - 280)), a)
        im.paste(self.qora, (0, 0), self.vinyetka)
        return im


# ------------------------------------------------------------------ ovoz va musiqa
async def _tts(matn, ovoz, fayl):
    import edge_tts
    await edge_tts.Communicate(matn, ovoz, rate="+6%").save(str(fayl))


def davomiylik(fayl):
    r = subprocess.run([ffmpeg(), "-i", str(fayl)], capture_output=True, text=True, encoding="utf-8", errors="ignore")
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else 0.0


def musiqa(fayl, uzunlik, sr=44100):
    n = int(uzunlik * sr)
    out = np.zeros(n, dtype=np.float32)
    beat = 60 / 118
    rng = np.random.default_rng(7)
    bass = [55, 55, 43.65, 49]

    def qosh(start, sig):
        s = int(start * sr)
        e = min(n, s + len(sig))
        if s < n:
            out[s:e] += sig[: e - s]

    tk = np.arange(int(0.35 * sr)) / sr
    kick = np.sin(2 * np.pi * (40 * tk + (110 / 8) * (1 - np.exp(-8 * tk)) * 1.0)) * np.exp(-tk * 9) * 0.9
    th = np.arange(int(0.05 * sr)) / sr
    hat = rng.uniform(-1, 1, len(th)) * np.exp(-th * 70) * 0.18
    hat = np.diff(np.concatenate([[0], hat]))  # oddiy yuqori chastota filtri
    ts = np.arange(int(0.18 * sr)) / sr
    snare = rng.uniform(-1, 1, len(ts)) * np.exp(-ts * 22) * 0.28
    i = 0
    while i * beat < uzunlik:
        t = i * beat
        qosh(t, kick)
        qosh(t + beat / 2, hat * 3)
        if i % 2:
            qosh(t, snare)
        f = bass[(i // 4) % 4] * 2
        tb = np.arange(int(beat * 0.85 * sr)) / sr
        saw = 2 * ((f * tb) % 1) - 1
        saw = np.convolve(saw, np.ones(12) / 12, mode="same")
        qosh(t, saw * np.exp(-tb * 3) * 0.16)
        i += 1
    fade = int(0.8 * sr)
    out[-fade:] *= np.linspace(1, 0, fade)
    out = np.clip(out / max(1e-6, np.abs(out).max()) * 0.8, -1, 1)
    pcm = (out * 32767).astype(np.int16)
    with wave.open(str(fayl), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


# ------------------------------------------------------------------ asosiy
def yasash(json_fayl):
    s = json.loads(Path(json_fayl).read_text(encoding="utf-8"))
    rang_d = s.get("rang") or {}
    rang = {
        "bg1": hex_rgb(rang_d.get("bg1"), (20, 30, 48)),
        "bg2": hex_rgb(rang_d.get("bg2"), (106, 17, 203)),
        "accent": hex_rgb(rang_d.get("accent"), (255, 214, 10)),
    }
    brand = s.get("brand", "")
    aloqa = s.get("aloqa", "")
    til = s.get("til", "uz")
    ovoz = OVOZLAR.get((til, s.get("ovoz", "erkak")), OVOZLAR[("uz", "erkak")])
    sahnalar = [Sahna(d, rang, aloqa) for d in s["sahnalar"]]
    if not sahnalar:
        raise SystemExit("Ssenariyda sahna yo'q.")

    config.VIDEOLAR.mkdir(exist_ok=True)
    nom = re.sub(r"[^a-z0-9]+", "-", (brand or "video").lower()).strip("-") or "video"
    chiqish = config.VIDEOLAR / f"{nom}-{datetime.now():%Y%m%d-%H%M%S}.mp4"
    tmp = Path(tempfile.mkdtemp(prefix="video_"))

    # 1) ovoz
    print("🎙  O'zbekcha ovoz yozilmoqda...")
    ovoz_bor = True
    try:
        async def hammasi():
            await asyncio.gather(*[_tts(lotinla(sh.ovoz_matn) if til == "uz" else sh.ovoz_matn, ovoz, tmp / f"v{i}.mp3")
                                   for i, sh in enumerate(sahnalar) if sh.ovoz_matn])
        asyncio.run(hammasi())
    except Exception as e:
        ovoz_bor = False
        print(f"⚠️  Ovoz yozilmadi ({e}). Video ovozsiz, faqat musiqa bilan chiqadi.")

    t = 0.0
    for i, sh in enumerate(sahnalar):
        f = tmp / f"v{i}.mp3"
        if ovoz_bor and f.exists():
            sh.ovoz_fayl = f
            sh.davom = max(1.8, davomiylik(f) + 0.45)
        else:
            sh.davom = max(1.8, min(3.8, len(sh.matn.split()) * 0.35 + 1.2))
        sh.boshi = t
        t += sh.davom
    jami = t

    # 2) audio: ovozlar + musiqa
    print("🎵 Musiqa va ovoz birlashtirilmoqda...")
    audio = tmp / "audio.m4a"
    mus = tmp / "musiqa.wav"
    musiqa(mus, jami + 0.1)
    if not s.get("musiqa", True):
        musiqa_vol = 0.0
    else:
        musiqa_vol = 0.20 if ovoz_bor else 0.6
    kirish = ["-i", str(mus)]
    filtr = [f"[0:a]volume={musiqa_vol}[m]"]
    belgilar = ["[m]"]
    k = 1
    for i, sh in enumerate(sahnalar):
        if sh.ovoz_fayl:
            kirish += ["-i", str(sh.ovoz_fayl)]
            ms = int((sh.boshi + 0.15) * 1000)
            filtr.append(f"[{k}:a]adelay={ms}:all=1,volume=1.6[v{k}]")
            belgilar.append(f"[v{k}]")
            k += 1
    filtr.append("".join(belgilar) + f"amix=inputs={len(belgilar)}:duration=first:normalize=0,alimiter=limit=0.95[a]")
    subprocess.run([ffmpeg(), "-y", "-loglevel", "error", *kirish, "-filter_complex", ";".join(filtr),
                    "-map", "[a]", "-ar", "44100", "-c:a", "aac", "-b:a", "160k", str(audio)], check=True)

    # 3) kadrlar
    print(f"🎬 Video chizilmoqda ({jami:.1f} soniya)...")
    fon = Fon(rang)
    brand_im = None
    if brand:
        fb = shrift(44)
        bw = int(fb.getlength(brand)) + 120
        brand_im = Image.new("RGBA", (bw, 84), (0, 0, 0, 0))
        d = ImageDraw.Draw(brand_im)
        d.rounded_rectangle([0, 0, bw - 1, 83], radius=42, fill=(0, 0, 0, 80))
        d.ellipse([30, 32, 50, 52], fill=rang["accent"])
        d.text((70, 42), brand, font=fb, fill=(255, 255, 255), anchor="lm")

    proc = subprocess.Popen(
        [ffmpeg(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
         "-r", str(FPS), "-i", "-", "-i", str(audio), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         "-pix_fmt", "yuv420p", "-c:a", "copy", "-shortest", "-movflags", "+faststart", str(chiqish)],
        stdin=subprocess.PIPE)

    kadrlar = int(jami * FPS)
    for n in range(kadrlar):
        t = n / FPS
        i = max(j for j, sh in enumerate(sahnalar) if t >= sh.boshi)
        sh = sahnalar[i]
        st = t - sh.boshi
        im = fon.chiz(t, i)

        # progress
        d = ImageDraw.Draw(im)
        m, gap, y, h = 48, 12, 56, 10
        w = (W - 2 * m - gap * (len(sahnalar) - 1)) / len(sahnalar)
        for j, s2 in enumerate(sahnalar):
            x = m + j * (w + gap)
            p = clamp((t - s2.boshi) / s2.davom)
            d.rounded_rectangle([x, y, x + w, y + h], radius=5, fill=(90, 90, 110))
            if p > 0:
                d.rounded_rectangle([x, y, x + max(h, w * p), y + h], radius=5, fill=(255, 255, 255))

        # emoji
        if sh.emoji:
            sc = ease_back(clamp(st / 0.45))
            if sc > 0.02:
                e = sh.emoji.resize((max(1, int(sh.emoji.width * sc)), max(1, int(sh.emoji.height * sc))), Image.BILINEAR)
                if sh.turi in ("hook", "taklif"):
                    e = e.rotate(math.sin(st * 28) * 7 * max(0, 1 - st / 1.2), resample=Image.BICUBIC, expand=True)
                cy = H * 0.27 + math.sin(st * 3) * 14
                im.paste(e, (int(W / 2 - e.width / 2), int(cy - e.height / 2)), e)

        # so'zlar
        for idx, (rim, cx, cy) in enumerate(sh.sozlar):
            p = clamp((st - (0.12 + idx * 0.085)) / 0.32)
            if p <= 0:
                continue
            sc = ease_back(p)
            r2 = rim if abs(sc - 1) < 0.01 else rim.resize((max(1, int(rim.width * sc)), max(1, int(rim.height * sc))), Image.BILINEAR)
            a = clamp(p * 1.6)
            if a < 1:
                r2 = r2.copy()
                r2.putalpha(r2.getchannel("A").point(lambda v, a=a: int(v * a)))
            yy = cy + (1 - ease_out(p)) * 40
            im.paste(r2, (int(cx - r2.width / 2), int(yy - r2.height / 2)), r2)

        # tugma (CTA / taklif)
        if sh.tugma:
            p = clamp((st - (0.35 + len(sh.sozlar) * 0.085)) / 0.35)
            if p > 0:
                pulse = 1 + 0.05 * math.sin(st * 7) if sh.turi == "cta" else 1
                sc = ease_back(p) * pulse
                tb = sh.tugma.resize((max(1, int(sh.tugma.width * sc)), max(1, int(sh.tugma.height * sc))), Image.BILINEAR)
                cy = sh.matn_past + 140
                im.paste(tb, (int(W / 2 - tb.width / 2), int(cy - tb.height / 2)), tb)

        # subtitr
        if sh.sub:
            p = clamp((st - 0.2) / 0.3)
            if p > 0:
                sb = sh.sub
                if p < 1:
                    sb = sb.copy()
                    sb.putalpha(sb.getchannel("A").point(lambda v, p=p: int(v * p)))
                im.paste(sb, (int(W / 2 - sb.width / 2), int(H * 0.775 - sb.height / 2)), sb)

        if brand_im:
            im.paste(brand_im, (int(W / 2 - brand_im.width / 2), H - 170), brand_im)

        # o'tish chaqnashi
        if st < 0.18 and i > 0:
            im = Image.blend(im, Image.new("RGB", (W, H), (255, 255, 255)), 0.35 * (1 - st / 0.18))

        proc.stdin.write(im.tobytes())
        if n % (FPS * 3) == 0:
            print(f"   {int(n / kadrlar * 100)}%", flush=True)

    proc.stdin.close()
    if proc.wait() != 0:
        raise SystemExit("❗ Videoni saqlab bo'lmadi (ffmpeg xatosi).")

    caption = s.get("caption", "")
    if caption:
        chiqish.with_suffix(".txt").write_text(caption, encoding="utf-8")
    print(f"✅ VIDEO TAYYOR: {chiqish}")
    print(f"   Davomiyligi: {jami:.1f} s | Ovoz: {'bor' if ovoz_bor else 'yoq'}")
    return chiqish


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Ishlatish: python agent/video_yasash.py ssenariy.json")
    yasash(sys.argv[1])
