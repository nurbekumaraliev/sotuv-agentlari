"""Sotuvchining "miyasi": Claude.

Ikki yo'l bor:
1) .env da ANTHROPIC_API_KEY bo'lsa: Claude API (24/7 ishlaydi, ishlatgancha to'lanadi).
2) Bo'lmasa: kompyuterdagi Claude Code CLI (terminalda `claude` ga kirilgan bo'lishi kerak).
"""
import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import config

log = logging.getLogger("ai")

# Server tomonidagi refusal-fallback faqat shu modellarda bor
FALLBACK_MODELLAR = {"claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5", "claude-fable-5-2", "claude-fable-5-1"}


def claude_cli():
    p = shutil.which("claude")
    if p:
        return p
    uy = Path.home()
    nomzodlar = [uy / ".local/bin/claude", uy / ".local/bin/claude.exe", uy / ".claude/local/claude"]
    la = os.environ.get("LOCALAPPDATA")
    if la:
        topilgan = sorted(Path(la).glob("Claude-Data/*/claude-code/*/*/claude.exe"),
                          key=lambda x: x.stat().st_mtime, reverse=True)
        nomzodlar += topilgan
    for n in nomzodlar:
        if n.exists():
            return str(n)
    return None


def qaysi_yol():
    config.env_yukla()
    if config.env("ANTHROPIC_API_KEY"):
        return "api"
    return "cli" if claude_cli() else None


def javob(system, xabarlar):
    """system: ko'rsatma matni; xabarlar: [{'role': 'user'|'assistant', 'content': str}]. Matn yoki None qaytaradi."""
    yol = qaysi_yol()
    if yol == "api":
        return _api(system, xabarlar)
    if yol == "cli":
        return _cli(system, xabarlar)
    log.error("Claude topilmadi: na API kalit, na Claude Code CLI.")
    return None


def _api(system, xabarlar):
    import anthropic

    model = config.env("CLAUDE_MODEL", "claude-opus-5-5")
    kw = dict(
        model=model,
        max_tokens=4000,
        system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        messages=xabarlar,
        output_config={"effort": "low"},
    )
    if model in FALLBACK_MODELLAR:
        kw.update(betas=["server-side-fallback-2026-07-01"], fallbacks="default")
    try:
        client = anthropic.Anthropic(api_key=config.env("ANTHROPIC_API_KEY"))
        r = client.beta.messages.create(**kw)
    except anthropic.AuthenticationError:
        log.error("Claude API kaliti noto'g'ri. /sozlash orqali qayta kiriting.")
        return None
    except anthropic.RateLimitError:
        log.warning("Claude API limiti. Birozdan keyin qayta urinadi.")
        return None
    except anthropic.APIStatusError as e:
        log.error("Claude API xatosi %s: %s", e.status_code, e.message)
        return None
    except anthropic.APIConnectionError:
        log.error("Internet yo'q yoki Claude API'ga ulanib bo'lmadi.")
        return None
    if r.stop_reason == "refusal":
        log.warning("Claude bu xabarga javob bermadi (refusal).")
        return None
    matn = "".join(b.text for b in r.content if b.type == "text").strip()
    return matn or None


def _cli(system, xabarlar):
    exe = claude_cli()
    suhbat = "\n".join(
        ("MIJOZ: " if m["role"] == "user" else "SOTUVCHI: ") + m["content"] for m in xabarlar
    )
    prompt = (
        f"{system}\n\n=== SUHBAT TARIXI ===\n{suhbat}\n\n"
        "Sotuvchining keyingi xabarini yoz. Faqat xabar matni va kerak bo'lsa teglar. Hech qanday vosita ishlatma."
    )
    try:
        r = subprocess.run(
            [exe, "-p", "--output-format", "text", "--max-turns", "1"],
            input=prompt, capture_output=True, text=True, encoding="utf-8",
            timeout=180, cwd=tempfile.gettempdir(),
        )
    except subprocess.TimeoutExpired:
        log.error("Claude Code CLI javob bermadi (vaqt tugadi).")
        return None
    chiqish = (r.stdout or "").strip()
    if r.returncode != 0 or not chiqish or "Not logged in" in chiqish:
        log.error("Claude Code CLI ishlamadi: %s %s. Terminalda `claude` ga kiring yoki API kalit qo'ying.",
                  chiqish[:200], (r.stderr or "")[:200])
        return None
    return chiqish
