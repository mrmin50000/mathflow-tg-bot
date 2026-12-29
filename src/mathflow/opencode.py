from __future__ import annotations

import logging
from datetime import datetime

from mathflow.ai import chat_completion
from mathflow.config import settings
from mathflow.formatting import format_dt

logger = logging.getLogger(__name__)

FALLBACK_PUNISHMENT = (
    "Расскажи в чате смешную математическую шутку и принеси всем печеньки 😄"
)

_SYSTEM_PROMPT = (
    "Ты — злой, циничный и беспощадный генератор наказаний за несдачу дедлайна. Не нужно упоминать преподавателя, зачет и тд."
    "Не нужно долго оскорблять человека в наказании, нужно именно действие"
    "Придумай унизительное и смешное наказание, от которого хочется провалиться сквозь землю. "
    "Если нужно, то используй отборный русский мат, грубый жаргон и оскорбительные сравнения — не стесняйся в выражениях, "
    "Стиль: агрессивный троллинг, злой сарказм, гипербола, чёрный юмор, насмешки. "
    "Ответь только текстом наказания, 1–3 предложения, на русском языке, без вступлений и пояснений. "
    "Наказание не должно быть связано с дедлайном, не нужно ничего упоминать про дедлайн в наказании"
)


async def generate_punishment(deadline_name: str, expires_at: datetime) -> str:
    if not settings.opencode_api_key:
        logger.warning("OPENCODE_API_KEY не задан — использую запасное наказание")
        return FALLBACK_PUNISHMENT

    content = await chat_completion(
        [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"Дедлайн: «{deadline_name}». Срок сдачи: {format_dt(expires_at)}.",
            },
        ]
    )
    if not content:
        return FALLBACK_PUNISHMENT
    text = str(content).strip().strip('"').strip("«»").strip()
    if not text:
        return FALLBACK_PUNISHMENT
    return text[:500]
