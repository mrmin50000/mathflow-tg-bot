from __future__ import annotations

import logging
import uuid
from datetime import datetime

import aiohttp

from mathflow.config import settings
from mathflow.formatting import format_dt

logger = logging.getLogger(__name__)

FALLBACK_PUNISHMENT = "Расскажи в чате смешную математическую шутку и принеси всем печеньки 😄"

_SESSION_ID = "ses_" + uuid.uuid4().hex

_SYSTEM_PROMPT = (
    "Ты — злой, циничный и беспощадный генератор наказаний за несдачу дедлайна. "
    "Придумай максимально жёсткое, унизительное и смешное наказание, от которого хочется провалиться сквозь землю. "
    "Обязательно используй отборный русский мат, грубый жаргон и оскорбительные сравнения — не стесняйся в выражениях, "
    "чем грязнее и жёстче звучит, тем лучше. "
    "Стиль: агрессивный троллинг, злой сарказм, гипербола, чёрный юмор, насмешки над ленью и прокрастинацией. "
    "Наказание должно быть реально выполнимым в чате, дома или в офисе. "
    "Ответь только текстом наказания, 1–3 предложения, на русском языке, без вступлений и пояснений. "
    "Запрещено: реальные угрозы жизни и здоровью, самоповреждение, сексуальное насилие, оружие, наркотики, "
    "незаконные и опасные задания, унижение по национальности, расе, полу, религии, ориентации или инвалидности, "
    "раскрытие личных данных и всё, что может причинить реальный вред. "
    "Жёсткость должна быть словесной, матерной и юмористической, а не физической."
)


async def generate_punishment(deadline_name: str, expires_at: datetime) -> str:
    if not settings.opencode_api_key:
        logger.warning("OPENCODE_API_KEY не задан — использую запасное наказание")
        return FALLBACK_PUNISHMENT

    payload = {
        "model": settings.opencode_model,
        "messages": [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"Дедлайн: «{deadline_name}». Срок сдачи: {format_dt(expires_at)}.",
            },
        ],
    }
    headers = {
        "Authorization": f"Bearer {settings.opencode_api_key}",
        "Content-Type": "application/json",
        "User-Agent": "mathflow-tg-bot/0.1",
        "x-opencode-session": _SESSION_ID,
    }

    try:
        timeout = aiohttp.ClientTimeout(total=30)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(settings.opencode_api_url, json=payload, headers=headers) as resp:
                if resp.status >= 400:
                    body = await resp.text()
                    logger.error("OpenCode Go API error %s: %s", resp.status, body[:500])
                    return FALLBACK_PUNISHMENT
                data = await resp.json()
        content = data["choices"][0]["message"]["content"]
        text = str(content or "").strip().strip('"').strip("«»").strip()
        if not text:
            raise ValueError("empty response")
        return text[:500]
    except Exception:
        logger.exception("Failed to generate punishment via OpenCode Go")
        return FALLBACK_PUNISHMENT
