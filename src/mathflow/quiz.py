from __future__ import annotations

import asyncio
import json
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from mathflow.ai import chat_completion, extract_json
from mathflow.config import settings
from mathflow.formatting import now_local
from mathflow.storage import storage

logger = logging.getLogger(__name__)

OPTION_LETTERS = ("A", "B", "C", "D")
RECENT_QUESTIONS_LIMIT = 15
MAX_STORED_QUIZZES = 20

QUIZ_SYSTEM_PROMPT = (
    "Ты составляешь короткие ТЕОРЕТИЧЕСКИЕ тесты по высшей математике для студентов, которые хотят поступить в ШАД "
    "Придумай ОДИН новый вопрос по указанной теме с 4 вариантами ответа, из которых ровно один правильный. "
    "Вопрос должен проверять понимание ТЕОРИИ: определение понятия, формулировку теоремы, свойство, "
    "условия применимости, связь между понятиями или типичное заблуждение. "
    "Категорически запрещены задачи на вычисление: нельзя просить вычислить предел, интеграл, производную, "
    "сумму ряда, определитель и т.п., а также вопросы, где ответ — число или результат вычисления. "
    "Все 4 варианта — осмысленные короткие формулировки (утверждения, определения, условия), а не числа. "
    "Вопрос должен быть сложности бакалавра прикладной математики и информатики и обязательно отличаться от ранее заданных вопросов. "
    "Ответ верни строго одним JSON-объектом без markdown и пояснений:\n"
    '{"question": "текст вопроса", "options": ["вариант A", "вариант B", "вариант C", "вариант D"], '
    '"correct_index": 0, "explanation": "краткое пояснение правильного ответа"}\n'
    "correct_index — число от 0 до 3. Варианты короткие, без букв A)/B) в начале. "
    "Пиши на русском языке, формулы — обычным текстом (например, x^2, sin(x), lim)."
)


@dataclass
class Quiz:
    id: int
    topic: str
    question: str
    options: list[str]
    correct_index: int
    explanation: str
    created_at: datetime
    answers: dict[int, int] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "topic": self.topic,
            "question": self.question,
            "options": self.options,
            "correct_index": self.correct_index,
            "explanation": self.explanation,
            "created_at": self.created_at.isoformat(),
            "answers": {
                str(user_id): option for user_id, option in self.answers.items()
            },
        }

    @classmethod
    def from_dict(cls, data: dict) -> Quiz:
        answers: dict[int, int] = {}
        raw_answers = data.get("answers") or {}
        if isinstance(raw_answers, dict):
            for raw_uid, option in raw_answers.items():
                try:
                    answers[int(raw_uid)] = int(option)
                except (TypeError, ValueError):
                    continue
        return cls(
            id=int(data["id"]),
            topic=str(data.get("topic", "")),
            question=str(data["question"]),
            options=[str(o) for o in data["options"]],
            correct_index=int(data["correct_index"]),
            explanation=str(data.get("explanation", "")),
            created_at=datetime.fromisoformat(data["created_at"]),
            answers=answers,
        )


def parse_quiz(raw) -> dict | None:
    """Validate a model-produced quiz object."""
    if not isinstance(raw, dict):
        return None
    question = str(raw.get("question", "")).strip()
    explanation = str(raw.get("explanation", "")).strip()
    options_raw = raw.get("options")
    if not question or not isinstance(options_raw, list) or len(options_raw) != 4:
        return None
    options = [str(o).strip() for o in options_raw]
    if any(not o for o in options):
        return None
    try:
        correct_index = int(raw.get("correct_index"))
    except (TypeError, ValueError):
        return None
    if not 0 <= correct_index <= 3:
        return None
    return {
        "question": question[:1000],
        "options": [o[:300] for o in options],
        "correct_index": correct_index,
        "explanation": explanation[:1000],
    }


def build_quiz_messages(
    topic: str, recent_questions: list[str] | None = None
) -> list[dict[str, str]]:
    system = QUIZ_SYSTEM_PROMPT
    if recent_questions:
        system += (
            "\n\nНе повторяй и не перефразируй эти недавние вопросы:\n"
            + "\n".join(f"- {q}" for q in recent_questions[-RECENT_QUESTIONS_LIMIT:])
        )
    return [
        {"role": "system", "content": system},
        {
            "role": "user",
            "content": f"Тема: {topic}. Придумай новый теоретический вопрос по этой теме (без задач на вычисление).",
        },
    ]


async def generate_quiz(
    topic: str, recent_questions: list[str] | None = None
) -> dict | None:
    messages = build_quiz_messages(topic, recent_questions)
    for attempt in range(2):
        content = await chat_completion(messages, temperature=0.9)
        parsed = parse_quiz(extract_json(content))
        if parsed:
            return parsed
        if content is not None:
            logger.warning(
                "Model returned invalid quiz JSON (attempt %s): %s",
                attempt + 1,
                content[:300],
            )
    return None


async def pick_quiz_topic() -> str | None:
    """Topic of the nearest active deadline that has a topic set."""
    now = now_local()
    deadlines = await storage.all()
    active = sorted(
        [
            d
            for d in deadlines
            if not d.expired_notified and d.expires_at > now and d.topic.strip()
        ],
        key=lambda d: d.expires_at,
    )
    if not active:
        return None
    return active[0].topic.strip()


async def create_quiz(topic: str) -> Quiz | None:
    recent = await quiz_storage.recent_questions()
    data = await generate_quiz(topic, recent)
    if not data:
        return None
    return await quiz_storage.create(topic=topic, **data)


def format_quiz_text(quiz: Quiz) -> str:
    lines = [
        "🧠 Квиз дня",
        f"Тема: {quiz.topic}",
        "",
        quiz.question,
        "",
    ]
    for index, option in enumerate(quiz.options[:4]):
        lines.append(f"{OPTION_LETTERS[index]}) {option}")
    lines.append("")
    if quiz.answers:
        lines.append(f"Ответили: {len(quiz.answers)}")
    else:
        lines.append("Выбери вариант ответа:")
    return "\n".join(lines)


class QuizStorage:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path or settings.quiz_state_file)
        self._lock = asyncio.Lock()

    def _load_unlocked(self) -> dict:
        default = {"next_id": 1, "recent_questions": [], "quizzes": {}, "scores": {}}
        if not self.path.exists():
            return default
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return default
            default.update(raw)
            if not isinstance(default.get("quizzes"), dict):
                default["quizzes"] = {}
            if not isinstance(default.get("scores"), dict):
                default["scores"] = {}
            if not isinstance(default.get("recent_questions"), list):
                default["recent_questions"] = []
            return default
        except Exception:
            logger.exception("Failed to read quiz state file %s", self.path)
            return default

    def _save_unlocked(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    async def create(
        self,
        *,
        topic: str,
        question: str,
        options: list[str],
        correct_index: int,
        explanation: str,
    ) -> Quiz:
        async with self._lock:
            data = self._load_unlocked()
            new_id = int(data.get("next_id", 1))
            quiz = Quiz(
                id=new_id,
                topic=topic,
                question=question,
                options=list(options),
                correct_index=int(correct_index),
                explanation=explanation,
                created_at=datetime.now(timezone.utc),
            )
            data["next_id"] = new_id + 1
            data["quizzes"][str(quiz.id)] = quiz.to_dict()
            recent = list(data.get("recent_questions", []))
            recent.append(question)
            data["recent_questions"] = recent[-RECENT_QUESTIONS_LIMIT:]
            quizzes = data["quizzes"]
            if len(quizzes) > MAX_STORED_QUIZZES:
                for old_key in sorted(quizzes, key=lambda k: int(k))[
                    : len(quizzes) - MAX_STORED_QUIZZES
                ]:
                    quizzes.pop(old_key, None)
            self._save_unlocked(data)
            return quiz

    async def get(self, quiz_id: int) -> Quiz | None:
        async with self._lock:
            data = self._load_unlocked()
            raw = data["quizzes"].get(str(quiz_id))
            if not raw:
                return None
            try:
                return Quiz.from_dict(raw)
            except Exception:
                return None

    async def recent_questions(self) -> list[str]:
        async with self._lock:
            return list(self._load_unlocked().get("recent_questions", []))

    async def vote(
        self, quiz_id: int, user_id: int, option_index: int, username: str = ""
    ) -> tuple[Quiz, bool, bool] | None:
        """Register a first vote. Returns (quiz, is_first_vote, is_correct) or None."""
        if option_index not in range(4):
            return None
        async with self._lock:
            data = self._load_unlocked()
            raw = data["quizzes"].get(str(quiz_id))
            if not raw:
                return None
            quiz = Quiz.from_dict(raw)
            if user_id in quiz.answers:
                return quiz, False, quiz.answers[user_id] == quiz.correct_index
            quiz.answers[user_id] = option_index
            raw["answers"] = {str(uid): opt for uid, opt in quiz.answers.items()}
            scores = data["scores"]
            key = str(user_id)
            entry = scores.get(key) or {"name": username, "correct": 0, "total": 0}
            entry["correct"] = int(entry.get("correct", 0)) + (
                1 if option_index == quiz.correct_index else 0
            )
            entry["total"] = int(entry.get("total", 0)) + 1
            if username:
                entry["name"] = username
            scores[key] = entry
            self._save_unlocked(data)
            return quiz, True, option_index == quiz.correct_index

    async def top(self, limit: int = 10) -> list[tuple[str, int, int]]:
        async with self._lock:
            scores = self._load_unlocked()["scores"]
        rows: list[tuple[str, int, int]] = []
        for entry in scores.values():
            rows.append(
                (
                    str(entry.get("name") or "—"),
                    int(entry.get("correct", 0)),
                    int(entry.get("total", 0)),
                )
            )
        rows.sort(key=lambda r: (-r[1], -r[2], r[0].lower()))
        return rows[:limit]


quiz_storage = QuizStorage()
