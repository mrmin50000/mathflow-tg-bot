from __future__ import annotations

import logging
import re
import uuid

import aiohttp

from mathflow.config import settings

logger = logging.getLogger(__name__)

SAYING_PROMPT = "Придумай вульгарную, народную, жаргонную поговорку на любую тему и с любым смыслом"

SAYING_EXAMPLES = [
    "Извержение вулкана на залупе таракана",
    "Бьюсь как хуй об ляжку",
    "Ебарь, пекарь и аптекарь",
]

FALLBACK_SAYING = "Семь бед — один хуй"

_SYSTEM_PROMPT = (
    "Ты придумываешь вульгарные народные жаргонные поговорки. "
    "Отвечай только одной новой короткой поговоркой на русском языке, "
    "без кавычек, пояснений, вступлений и лишних слов. Не повторяй примеры."
)

_PREFIX_RE = re.compile(r"^(поговорка|ответ)\s*:\s*", re.I)
_DASH_RE = re.compile(r"^[-—–]\s*")
_SESSION_ID = "ses_" + uuid.uuid4().hex


def build_saying_messages() -> list[dict[str, str]]:
    messages: list[dict[str, str]] = [{"role": "system", "content": _SYSTEM_PROMPT}]
    for example in SAYING_EXAMPLES:
        messages.append({"role": "user", "content": SAYING_PROMPT})
        messages.append({"role": "assistant", "content": example})
    messages.append({"role": "user", "content": SAYING_PROMPT})
    return messages


def clean_saying(raw: str) -> str:
    text = str(raw or "").strip()
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return ""
    text = lines[0]
    text = _PREFIX_RE.sub("", text).strip()
    text = _DASH_RE.sub("", text).strip()
    while len(text) >= 2 and text[0] in "\"'«»“”„" and text[-1] in "\"'«»“”„":
        text = text[1:-1].strip()
    text = text.strip("\"'«»“”„").strip()
    return text[:200]


async def generate_saying() -> str:
    if not settings.opencode_api_key:
        logger.warning("OPENCODE_API_KEY не задан — использую запасную поговорку")
        return FALLBACK_SAYING

    payload = {
        "model": settings.opencode_model,
        "messages": build_saying_messages(),
    }
    headers = {
        "Authorization": f"Bearer {settings.opencode_api_key}",
        "Content-Type": "application/json",
        "User-Agent": "mathflow-tg-bot/0.2",
        "x-opencode-session": _SESSION_ID,
    }

    try:
        timeout = aiohttp.ClientTimeout(total=30)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(settings.opencode_api_url, json=payload, headers=headers) as resp:
                if resp.status >= 400:
                    body = await resp.text()
                    logger.error("OpenCode Go API error %s: %s", resp.status, body[:500])
                    return FALLBACK_SAYING
                data = await resp.json()
        content = data["choices"][0]["message"]["content"]
        text = clean_saying(str(content or ""))
        if not text:
            raise ValueError("empty response")
        return text
    except Exception:
        logger.exception("Failed to generate saying via OpenCode Go")
        return FALLBACK_SAYING


def format_saying(saying: str) -> str:
    return f"🗣 Поговорка дня\n\n«{saying}»"
