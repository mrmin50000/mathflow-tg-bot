from __future__ import annotations

import json
import logging
import re
import uuid

import aiohttp

from mathflow.config import settings

logger = logging.getLogger(__name__)

_SESSION_ID = "ses_" + uuid.uuid4().hex


async def chat_completion(
    messages: list[dict[str, str]],
    *,
    temperature: float | None = None,
    timeout: float = 30.0,
) -> str | None:
    """Call the OpenCode Go OpenAI-compatible API. Returns None on any failure."""
    if not settings.opencode_api_key:
        logger.warning("OPENCODE_API_KEY не задан — запрос к модели пропущен")
        return None

    payload: dict = {"model": settings.opencode_model, "messages": messages}
    if temperature is not None:
        payload["temperature"] = temperature

    headers = {
        "Authorization": f"Bearer {settings.opencode_api_key}",
        "Content-Type": "application/json",
        "User-Agent": "mathflow-tg-bot/0.2",
        "x-opencode-session": _SESSION_ID,
    }

    try:
        client_timeout = aiohttp.ClientTimeout(total=timeout)
        async with aiohttp.ClientSession(timeout=client_timeout) as session:
            async with session.post(
                settings.opencode_api_url, json=payload, headers=headers
            ) as resp:
                if resp.status >= 400:
                    body = await resp.text()
                    logger.error("OpenCode Go API error %s: %s", resp.status, body[:500])
                    return None
                data = await resp.json()
        content = data["choices"][0]["message"]["content"]
        text = str(content or "").strip()
        return text or None
    except Exception:
        logger.exception("Failed to get completion via OpenCode Go")
        return None


def extract_json(text: str | None):
    """Extract a JSON object/array from a model response (handles code fences and prose)."""
    if not text:
        return None
    cleaned = re.sub(r"```(?:json)?", "", text, flags=re.IGNORECASE).replace("```", "").strip()
    try:
        return json.loads(cleaned)
    except Exception:
        pass
    decoder = json.JSONDecoder()
    for index, char in enumerate(cleaned):
        if char in "{[":
            try:
                obj, _ = decoder.raw_decode(cleaned[index:])
                return obj
            except Exception:
                continue
    return None
