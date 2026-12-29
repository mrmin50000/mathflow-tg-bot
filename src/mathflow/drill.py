from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from mathflow.ai import chat_completion, extract_json

logger = logging.getLogger(__name__)

DRILL_TASKS_COUNT = 3

DRILL_SYSTEM_PROMPT = (
    "Ты составляешь короткие тренировочные задачи по высшей математике. "
    "Придумай ровно {count} разные задачи по указанной теме и уровню сложности. "
    "Задачи должны быть решаемыми в уме или на паре строк, с коротким ответом (число, выражение, формула). "
    "Ответ верни строго JSON-массивом из {count} объектов без markdown и пояснений:\n"
    '[{"problem": "условие задачи", "answer": "правильный ответ", "hint": "короткая подсказка", '
    '"solution": "краткое решение в 1-3 предложения"}]\n'
    "Пиши на русском языке, формулы — обычным текстом (например, x^2, sin(x), lim)."
)

CHECK_SYSTEM_PROMPT = (
    "Ты проверяешь ответ студента на математическую задачу. "
    "Сравни ответ студента с правильным ответом по смыслу и математической эквивалентности "
    "(например, x^2/2 + C и 0.5*x^2 + C — один и тот же ответ). "
    "Ответ верни строго одним JSON-объектом без markdown и пояснений:\n"
    '{"correct": true, "comment": "краткое пояснение, что верно или где ошибка"}'
)


@dataclass
class DrillTask:
    problem: str
    answer: str
    hint: str = ""
    solution: str = ""


@dataclass
class DrillSession:
    chat_id: int
    user_id: int
    topic: str
    level: str
    tasks: list[DrillTask]
    index: int = 0
    correct: int = 0
    skipped: int = 0

    @property
    def current_task(self) -> DrillTask | None:
        if 0 <= self.index < len(self.tasks):
            return self.tasks[self.index]
        return None

    @property
    def is_finished(self) -> bool:
        return self.index >= len(self.tasks)


def _parse_tasks(raw) -> list[DrillTask] | None:
    if isinstance(raw, dict):
        raw = raw.get("tasks") or raw.get("problems")
    if not isinstance(raw, list):
        return None
    tasks: list[DrillTask] = []
    for item in raw[:DRILL_TASKS_COUNT]:
        if not isinstance(item, dict):
            return None
        problem = str(item.get("problem", "")).strip()
        answer = str(item.get("answer", "")).strip()
        if not problem or not answer:
            return None
        tasks.append(
            DrillTask(
                problem=problem[:1000],
                answer=answer[:300],
                hint=str(item.get("hint", "")).strip()[:500],
                solution=str(item.get("solution", "")).strip()[:1000],
            )
        )
    if len(tasks) != DRILL_TASKS_COUNT:
        return None
    return tasks


def build_drill_messages(topic: str, level: str) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": DRILL_SYSTEM_PROMPT.replace("{count}", str(DRILL_TASKS_COUNT))},
        {"role": "user", "content": f"Тема: {topic}. Уровень сложности: {level}."},
    ]


async def generate_drill_tasks(topic: str, level: str = "средний") -> list[DrillTask] | None:
    messages = build_drill_messages(topic, level)
    for attempt in range(2):
        content = await chat_completion(messages, temperature=0.8)
        tasks = _parse_tasks(extract_json(content))
        if tasks:
            return tasks
        if content is not None:
            logger.warning("Model returned invalid drill JSON (attempt %s): %s", attempt + 1, content[:300])
    return None


def normalize_answer(text: str) -> str:
    text = (text or "").lower().replace("ё", "е")
    text = text.replace(" ", "").replace("$", "").replace("\\", "")
    text = text.replace("\\left", "").replace("\\right", "")
    text = text.replace("{", "").replace("}", "")
    text = re.sub(r"\*+", "", text)
    return text.strip(".,;")


def answers_equal_fallback(correct: str, user_answer: str) -> bool:
    correct_norm = normalize_answer(correct)
    user_norm = normalize_answer(user_answer)
    if not correct_norm or not user_norm:
        return False
    return correct_norm == user_norm


async def check_drill_answer(task: DrillTask, user_answer: str) -> tuple[bool, str]:
    """Check the student's answer via the model, with a simple normalized fallback."""
    if answers_equal_fallback(task.answer, user_answer):
        return True, ""
    content = await chat_completion(
        [
            {"role": "system", "content": CHECK_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    f"Задача: {task.problem}\n"
                    f"Правильный ответ: {task.answer}\n"
                    f"Ответ студента: {user_answer}"
                ),
            },
        ],
        temperature=0.0,
    )
    parsed = extract_json(content)
    if isinstance(parsed, dict) and isinstance(parsed.get("correct"), bool):
        return bool(parsed["correct"]), str(parsed.get("comment", "")).strip()
    return False, ""


def format_task_text(session: DrillSession) -> str:
    task = session.current_task
    if task is None:
        return ""
    return (
        f"📝 Тренажёр: {session.topic} ({session.level})\n"
        f"Задача {session.index + 1}/{len(session.tasks)}\n\n"
        f"{task.problem}\n\n"
        "Напиши ответ сообщением (или используй кнопки ниже). /cancel — выйти."
    )


def format_summary(session: DrillSession) -> str:
    lines = [
        "🏁 Тренировка завершена!",
        f"Тема: {session.topic} ({session.level})",
        f"Верно: {session.correct} из {len(session.tasks)}",
    ]
    if session.skipped:
        lines.append(f"Пропущено: {session.skipped}")
    return "\n".join(lines)
