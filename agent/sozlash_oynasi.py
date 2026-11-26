"""Sozlash oynasi: brauzerda ochiladi, o'quvchi kalit va kodlarini O'ZI kiritadi.

Ma'lumotlar faqat shu kompyuterda saqlanadi (.env va .mahalliy/), Claude chatiga tushmaydi.
Ishga tushirish:  python agent/sozlash_oynasi.py
"""
import asyncio
import json
import socket
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

import config
import tg
import ai

LOOP = asyncio.new_event_loop()
asyncio.set_event_loop(LOOP)
HOLAT = {"client": None, "phone": None, "hash": None}


def run(coro):
    return LOOP.run_until_complete(coro)


# ---------------------------------------------------------------- Telegram
async def tg_kod(api_id, api_hash, phone):
    config.env_yoz(TG_API_ID=api_id, TG_API_HASH=api_hash, TG_PHONE=phone)
    if HOLAT["client"]:
        try:
            await HOLAT["client"].disconnect()
        except Exception:
            pass
    c = tg.yangi_mijoz("")
    await c.connect()
    sent = await c.send_code_request(phone)
    HOLAT.update(client=c, phone=phone, hash=sent.phone_code_hash)
    return {"ok": True}


async def tg_ulash(code, password):
    from telethon.errors import SessionPasswordNeededError, PhoneCodeInvalidError, PhoneCodeExpiredError, PasswordHashInvalidError
    c = HOLAT["client"]
    if not c:
        return {"ok": False, "xato": "Avval kod so'rang."}
    try:
        if code:
            try:
                await c.sign_in(phone=HOLAT["phone"], code=code, phone_code_hash=HOLAT["hash"])
            except SessionPasswordNeededError:
                if not password:
                    return {"ok": False, "parol_kerak": True}
                await c.sign_in(password=password)
        elif password:
            await c.sign_in(password=password)
    except PhoneCodeInvalidError:
        return {"ok": False, "xato": "Kod noto'g'ri. Qaytadan kiriting."}
    except PhoneCodeExpiredError:
        return {"ok": False, "xato": "Kod eskirgan. Yangi kod so'rang."}
    except PasswordHashInvalidError:
        return {"ok": False, "parol_kerak": True, "xato": "Ikki bosqichli parol noto'g'ri."}
    me = await c.get_me()
    config.SESSIYA.write_text(c.session.save(), encoding="utf-8")
    return {"ok": True, "ism": f"{me.first_name or ''} {me.last_name or ''}".strip(), "username": me.username or ""}


async def tg_kanal(kanal):
    from telethon.tl.types import Channel
    if not tg.ulangan():
        return {"ok": False, "xato": "Avval 1-qadamda Telegram akkauntingizni ulang."}
    kanal = kanal.strip().replace("https://", "").replace("http://", "").replace("t.me/", "@")
    if kanal and not kanal.startswith("@") and not kanal.lstrip("-").isdigit():
        kanal = "@" + kanal
    c = tg.mijoz()
    async with c:
        ent = await c.get_entity(kanal)
        if not isinstance(ent, Channel):
            return {"ok": False, "xato": "Bu kanal emas. Kanal manzilini kiriting (masalan @mening_kanalim)."}
        if not (ent.creator or (ent.admin_rights and ent.admin_rights.post_messages)):
            return {"ok": False, "xato": "Siz bu kanalda post joylay olmaysiz. Kanal egasi yoki admin bo'lishingiz kerak."}
    config.env_yoz(TG_KANAL=kanal)
    return {"ok": True, "nom": ent.title}


# ---------------------------------------------------------------- Claude
def claude_tekshir(kalit, model):
    if kalit:
        import anthropic
        try:
            anthropic.Anthropic(api_key=kalit).models.list(limit=1)
        except anthropic.AuthenticationError:
            return {"ok": False, "xato": "API kalit noto'g'ri."}
        except Exception as e:
            return {"ok": False, "xato": f"Tekshirib bo'lmadi: {e}"}
        config.env_yoz(ANTHROPIC_API_KEY=kalit, CLAUDE_MODEL=model or "claude-opus-5-5", SOTUVCHI_REJIM="api")
        return {"ok": True, "yol": "24/7 rejim (API kalit)"}
    config.env_yoz(SOTUVCHI_REJIM="claude", ANTHROPIC_API_KEY="")
    return {"ok": True, "yol": "Claude Code obunangiz orqali"}


# ---------------------------------------------------------------- Instagram / WhatsApp
def ig_ula(token):
    import time
    import instagram
    try:
        me = instagram.men(token)
    except Exception as e:
        return {"ok": False, "xato": f"Token ishlamadi: {e}"}
    config.env_yoz(IG_TOKEN=token, IG_USER_ID=str(me.get("user_id", "")), IG_USERNAME=me.get("username", ""),
                   IG_TOKEN_SANA=str(int(time.time())))
    return {"ok": True, "nom": "@" + me.get("username", "")}


def wa_ula(d):
    import whatsapp
    token, phone_id = d.get("token", "").strip(), d.get("phone_id", "").strip()
    try:
        info = whatsapp.raqam_info(token, phone_id)
    except Exception as e:
        return {"ok": False, "xato": f"Token yoki Phone number ID noto'g'ri: {e}"}
    config.env_yoz(WA_TOKEN=token, WA_PHONE_ID=phone_id, WA_WABA_ID=d.get("waba_id", "").strip(),
                   META_APP_ID=d.get("app_id", "").strip(), META_APP_SECRET=d.get("app_secret", "").strip())
    whatsapp.verify_token()
    import tunnel
    ogoh = "" if tunnel.cloudflared() else " ⚠️ cloudflared o'rnatilmagan: Claude Code'ga 'cloudflared o'rnat' deb yozing."
    return {"ok": True, "nom": f"{info.get('display_phone_number')} ({info.get('verified_name', '')})" + ogoh}


def holat():
    config.env_yukla()
    return {
        "telegram": tg.ulangan(),
        "instagram": ("@" + config.env("IG_USERNAME")) if config.env("IG_TOKEN") else "",
        "whatsapp": config.env("WA_PHONE_ID") if config.env("WA_TOKEN") else "",
        "kanal": config.env("TG_KANAL"),
        "claude": {"api": "24/7 (API kalit)", "claude": "Claude Code obunasi"}.get(config.env("SOTUVCHI_REJIM"), ""),
        "biznes": config.BIZNES.exists(),
    }


# ---------------------------------------------------------------- Web
class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, d, code=200):
        b = json.dumps(d, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path == "/api/holat":
            return self._json(holat())
        b = SAHIFA.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_POST(self):
        if self.headers.get("Origin") not in (None, f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"):
            return self._json({"ok": False, "xato": "Ruxsat yo'q"}, 403)
        n = int(self.headers.get("Content-Length") or 0)
        d = json.loads(self.rfile.read(n) or b"{}")
        try:
            if self.path == "/api/tg/kod":
                return self._json(run(tg_kod(d["api_id"].strip(), d["api_hash"].strip(), d["phone"].strip().replace(" ", ""))))
            if self.path == "/api/tg/ulash":
                return self._json(run(tg_ulash(d.get("code", "").strip(), d.get("password", ""))))
            if self.path == "/api/kanal":
                return self._json(run(tg_kanal(d["kanal"])))
            if self.path == "/api/instagram":
                return self._json(ig_ula(d.get("token", "").strip()))
            if self.path == "/api/whatsapp":
                return self._json(wa_ula(d))
            if self.path == "/api/claude":
                return self._json(claude_tekshir(d.get("kalit", "").strip(), d.get("model", "").strip()))
            if self.path == "/api/tugat":
                self._json({"ok": True})
                print("✅ SOZLASH TUGADI")
                threading.Thread(target=SERVER.shutdown, daemon=True).start()
                return
        except SystemExit as e:
            return self._json({"ok": False, "xato": str(e)})
        except Exception as e:
            return self._json({"ok": False, "xato": f"{type(e).__name__}: {e}"})
        self._json({"ok": False, "xato": "Noma'lum so'rov"}, 404)


SAHIFA = r"""<!doctype html><html lang="uz"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Sotuv Agentlari: sozlash</title>
<style>
:root{--bg:#0e0f14;--card:#171923;--line:#2a2d3a;--fg:#f2f3f7;--mut:#9ea3b5;--acc:#ffd60a;--ok:#34d399;--err:#f87171}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
.w{max-width:640px;margin:0 auto;padding:28px 16px 60px}h1{font-size:26px;margin:0 0 4px}.sub{color:var(--mut);margin:0 0 22px}
.card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:18px;margin:14px 0}
.card h2{font-size:17px;margin:0 0 4px;display:flex;gap:8px;align-items:center}.card p{color:var(--mut);margin:4px 0 12px}
label{display:block;font-size:13px;color:var(--mut);margin:10px 0 4px}input,select{width:100%;padding:11px 12px;border-radius:10px;border:1px solid var(--line);background:#0b0c11;color:var(--fg);font-size:15px}
button{margin-top:12px;border:0;border-radius:10px;padding:11px 16px;font-weight:700;font-size:15px;background:var(--acc);color:#111;cursor:pointer}
button.g{background:#2a2d3a;color:var(--fg)}button:disabled{opacity:.5}
.msg{margin-top:10px;font-size:14px}.ok{color:var(--ok)}.err{color:var(--err)}.badge{font-size:12px;padding:2px 8px;border-radius:99px;background:#2a2d3a;color:var(--mut);margin-left:auto}
.badge.ok{background:rgba(52,211,153,.15);color:var(--ok)}.hide{display:none}ol{color:var(--mut);padding-left:20px;margin:6px 0}a{color:var(--acc)}
.soon{opacity:.55}
</style></head><body><div class="w">
<h1>🚀 Sotuv Agentlari</h1><p class="sub">Ma'lumotlaringizni shu yerga kiriting. Ular faqat sizning kompyuteringizda saqlanadi.</p>

<div class="card" id="c1"><h2>1. 📱 Telegram akkaunt <span class="badge" id="b1">ulanmagan</span></h2>
<p>Sotuvchi agent shu akkaunt nomidan mijozlarga javob beradi, video agent esa kanalingizga post joylaydi.</p>
<ol><li><a href="https://my.telegram.org/apps" target="_blank">my.telegram.org</a> saytiga kiring (telefon raqamingiz bilan)</li>
<li><b>API development tools</b> bo'limini oching, istalgan nom yozib ilova yarating</li>
<li><b>App api_id</b> va <b>App api_hash</b> ni shu yerga ko'chiring</li></ol>
<div id="tgA"><label>api_id</label><input id="api_id" inputmode="numeric" autocomplete="off">
<label>api_hash</label><input id="api_hash" autocomplete="off">
<label>Telefon raqam (+998...)</label><input id="phone" placeholder="+998901234567">
<button id="kodBtn">Kod yuborish</button></div>
<div id="tgB" class="hide"><label>Telegram'ga kelgan kod</label><input id="code" inputmode="numeric" autocomplete="one-time-code">
<div id="pwBox" class="hide"><label>Ikki bosqichli parol (Cloud password)</label><input id="password" type="password" autocomplete="current-password"></div>
<button id="ulaBtn">Ulash</button></div>
<div class="msg" id="m1"></div></div>

<div class="card" id="c2"><h2>2. 📢 Telegram kanal <span class="badge" id="b2">kiritilmagan</span></h2>
<p>Video agent tayyor videolarni shu kanalga joylaydi. Siz kanal egasi yoki admini bo'lishingiz kerak.</p>
<label>Kanal manzili</label><input id="kanal" placeholder="@mening_kanalim yoki https://t.me/...">
<button id="kanalBtn">Saqlash</button><div class="msg" id="m2"></div></div>

<div class="card" id="c3"><h2>3. 🧠 Claude (sotuvchining miyasi) <span class="badge" id="b3">tanlanmagan</span></h2>
<p><b>Tavsiya:</b> kalitni bo'sh qoldirib, "Saqlash"ni bosing. Shunda mijozlarga <b>Claude Code'ning o'zi</b>, sizning obunangiz orqali javob yozadi. Buni Claude oynasida jonli ko'rib turasiz.</p>
<p>Ixtiyoriy <b>24/7 rejim</b>: kompyuter o'chiq bo'lsa ham javob berishi kerak bo'lsa, <a href="https://console.anthropic.com/settings/keys" target="_blank">console.anthropic.com</a> saytidan API kalit oling (ishlatgancha alohida to'lanadi).</p>
<label>Claude API kalit (bo'sh qoldirsa bo'ladi)</label><input id="kalit" type="password" placeholder="bo'sh = Claude Code obunasi" autocomplete="off">
<label>Model</label><select id="model"><option value="claude-opus-5-5">Claude Opus 5.5: eng aqlli (tavsiya)</option><option value="claude-sonnet-5-5">Claude Sonnet 5.5: tez va arzonroq</option><option value="claude-haiku-5-5">Claude Haiku 5.5: eng arzon</option></select>
<button id="clBtn">Saqlash</button><div class="msg" id="m3"></div></div>

<div class="card"><h2>4. 📸 Instagram <span class="badge" id="b4">ulanmagan</span></h2>
<p>Video agent Reels joylaydi, sotuvchi esa direktga yozganlarga javob beradi.</p>
<ol><li>Instagram akkauntingiz <b>Professional</b> (Business yoki Creator) bo'lsin: Instagram → Sozlamalar → Akkaunt turi</li>
<li><a href="https://developers.facebook.com/apps/creation/" target="_blank">developers.facebook.com</a> saytida <b>Create App</b> → <b>"Manage messaging &amp; content on Instagram"</b> ni tanlang</li>
<li>Ilova ichida <b>API setup with Instagram login</b> → <b>Add account</b> → Instagram'ingizga kiring</li>
<li><b>Generate token</b> tugmasini bosing va tokenni shu yerga qo'ying</li>
<li>Agar mijoz xabarlari kelmasa: ilovani <b>Live</b> rejimga o'tkazing (App settings → Basic'da Privacy Policy havolasi kerak)</li></ol>
<label>Instagram token</label><input id="igtok" type="password" autocomplete="off">
<button id="igBtn">Ulash</button><div class="msg" id="m4"></div></div>

<div class="card"><h2>5. 💬 WhatsApp <span class="badge" id="b5">ulanmagan</span></h2>
<p>Rasmiy WhatsApp Business API. Sotuvchi yozganlarga javob beradi, video agent esa videoni mijozlarga yuboradi.</p>
<ol><li><a href="https://developers.facebook.com/apps/creation/" target="_blank">developers.facebook.com</a> → <b>Create App</b> → <b>"Connect with customers through WhatsApp"</b></li>
<li><b>WhatsApp → API Setup</b> bo'limida raqamingizni qo'shing. U yerdan <b>Phone number ID</b> va <b>WhatsApp Business Account ID</b> ni oling</li>
<li>Doimiy token: <a href="https://business.facebook.com/settings/system-users" target="_blank">business.facebook.com → System users</a> → Add (Admin) → Assign assets (ilova + WhatsApp akkaunt, Full control) → <b>Generate token</b> (whatsapp_business_messaging, whatsapp_business_management, muddati: Never)</li>
<li><b>App ID</b> va <b>App Secret</b>: ilova → App settings → Basic</li></ol>
<label>Doimiy token</label><input id="watok" type="password" autocomplete="off">
<label>Phone number ID</label><input id="waphone" autocomplete="off">
<label>WhatsApp Business Account ID</label><input id="wawaba" autocomplete="off">
<label>App ID</label><input id="waapp" autocomplete="off">
<label>App Secret</label><input id="wasec" type="password" autocomplete="off">
<button id="waBtn">Ulash</button><div class="msg" id="m5"></div></div>

<button id="tugBtn" style="width:100%;padding:15px">✅ Tayyor, Claude Code'ga qaytaman</button>
<div class="msg" id="m9"></div>
</div>
<script>
const $=i=>document.getElementById(i);
async function post(u,d){const r=await fetch(u,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d)});return r.json()}
function say(el,t,ok){el.textContent=t;el.className='msg '+(ok?'ok':'err')}
async function yangila(){const h=await (await fetch('/api/holat')).json();
 if(h.telegram){$('b1').textContent='ulangan ✓';$('b1').className='badge ok'}
 if(h.kanal){$('b2').textContent=h.kanal+' ✓';$('b2').className='badge ok'}
 if(h.claude){$('b3').textContent=h.claude+' ✓';$('b3').className='badge ok'}
 if(h.instagram){$('b4').textContent=h.instagram+' ✓';$('b4').className='badge ok'}
 if(h.whatsapp){$('b5').textContent='ulangan ✓';$('b5').className='badge ok'}}
$('igBtn').onclick=async()=>{const b=$('igBtn');b.disabled=true;say($('m4'),'Tekshirilmoqda...',true);
 try{const r=await post('/api/instagram',{token:$('igtok').value});r.ok?(say($('m4'),'✅ Ulandi: '+r.nom,true),$('igtok').value='',yangila()):say($('m4'),r.xato,false)}finally{b.disabled=false}};
$('waBtn').onclick=async()=>{const b=$('waBtn');b.disabled=true;say($('m5'),'Tekshirilmoqda...',true);
 try{const r=await post('/api/whatsapp',{token:$('watok').value,phone_id:$('waphone').value,waba_id:$('wawaba').value,app_id:$('waapp').value,app_secret:$('wasec').value});
 r.ok?(say($('m5'),'✅ Ulandi: '+r.nom,true),$('watok').value='',$('wasec').value='',yangila()):say($('m5'),r.xato,false)}finally{b.disabled=false}};
$('kodBtn').onclick=async()=>{const b=$('kodBtn');b.disabled=true;say($('m1'),'Yuborilmoqda...',true);
 try{const r=await post('/api/tg/kod',{api_id:$('api_id').value,api_hash:$('api_hash').value,phone:$('phone').value});
 if(r.ok){$('tgB').classList.remove('hide');say($('m1'),'📩 Kod Telegram ilovangizga yuborildi.',true);$('code').focus()}else say($('m1'),r.xato,false)}
 finally{b.disabled=false}};
$('ulaBtn').onclick=async()=>{const b=$('ulaBtn');b.disabled=true;
 try{const r=await post('/api/tg/ulash',{code:$('code').value,password:$('password').value});
 if(r.ok){say($('m1'),'✅ Ulandi: '+r.ism+(r.username?' (@'+r.username+')':''),true);$('tgA').classList.add('hide');$('tgB').classList.add('hide');yangila()}
 else if(r.parol_kerak){$('pwBox').classList.remove('hide');say($('m1'),r.xato||'Akkauntingizda ikki bosqichli parol bor, uni kiriting.',false);$('password').focus()}
 else say($('m1'),r.xato,false)}finally{b.disabled=false}};
$('kanalBtn').onclick=async()=>{const r=await post('/api/kanal',{kanal:$('kanal').value});r.ok?(say($('m2'),'✅ Saqlandi: '+r.nom,true),yangila()):say($('m2'),r.xato,false)};
$('clBtn').onclick=async()=>{const b=$('clBtn');b.disabled=true;say($('m3'),'Tekshirilmoqda...',true);
 try{const r=await post('/api/claude',{kalit:$('kalit').value,model:$('model').value});r.ok?(say($('m3'),'✅ '+r.yol,true),$('kalit').value='',yangila()):say($('m3'),r.xato,false)}finally{b.disabled=false}};
$('tugBtn').onclick=async()=>{await post('/api/tugat',{});say($('m9'),'Tayyor! Bu oynani yopib, Claude Code\'ga qayting va "tayyor" deb yozing.',true)};
yangila();
</script></body></html>"""


def bosh_port(boshlang=8765):
    for p in range(boshlang, boshlang + 30):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", p)) != 0:
                return p
    return boshlang


PORT = bosh_port()
SERVER = HTTPServer(("127.0.0.1", PORT), H)

if __name__ == "__main__":
    url = f"http://127.0.0.1:{PORT}"
    print(f"🌐 Sozlash oynasi ochildi: {url}")
    print("O'quvchi brauzerda ma'lumotlarini kiritadi. Tugagach 'SOZLASH TUGADI' yoziladi.")
    sys.stdout.flush()
    if "--brauzersiz" not in sys.argv:
        webbrowser.open(url)
    try:
        SERVER.serve_forever()
    finally:
        c = HOLAT["client"]
        if c:
            try:
                run(c.disconnect())
            except Exception:
                pass
