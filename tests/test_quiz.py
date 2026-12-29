import asyncio
from datetime import datetime, timedelta, timezone

from mathflow import quiz as quiz_module
from mathflow.quiz import (
    OPTION_LETTERS,
    Quiz,
    QuizStorage,
    build_quiz_messages,
    format_quiz_text,
    parse_quiz,
    pick_quiz_topic,
)
from mathflow.storage import Deadline


def _valid_quiz_payload():
    return {
        "question": "Чему равен предел (1+1/n)^n?",
        "options": ["1", "e", "0", "бесконечность"],
        "correct_index": 1,
        "explanation": "Второй замечательный предел.",
    }


def test_parse_quiz_valid_and_invalid():
    parsed = parse_quiz(_valid_quiz_payload())
    assert parsed is not None
    assert parsed["correct_index"] == 1
    assert len(parsed["options"]) == 4

    assert parse_quiz({**_valid_quiz_payload(), "options": ["1", "2", "3"]}) is None
    assert parse_quiz({**_valid_quiz_payload(), "correct_index": 4}) is None
    assert parse_quiz({**_valid_quiz_payload(), "correct_index": "x"}) is None
    assert parse_quiz({**_valid_quiz_payload(), "question": ""}) is None
    assert parse_quiz([]) is None
    assert parse_quiz(None) is None


def test_build_quiz_messages_includes_topic_and_recent():
    messages = build_quiz_messages("интегралы", ["Старый вопрос 1", "Старый вопрос 2"])
    system = messages[0]["content"]
    assert "Старый вопрос 1" in system
    assert "Старый вопрос 2" in system
    assert "интегралы" in messages[1]["content"]


def test_quiz_prompt_requires_theory_and_forbids_calculations():
    messages = build_quiz_messages("интегралы")
    system = messages[0]["content"].lower()
    assert "теоретическ" in system
    assert "теорем" in system
    assert "запрещены задачи на вычисление" in system
    assert "вычислить предел" in system
    assert "теоретический вопрос" in messages[1]["content"].lower()


def test_format_quiz_text():
    quiz = Quiz(
        id=1,
        topic="ряды",
        question="Сходится ли гармонический ряд?",
        options=["да", "нет", "зависит", "не существует"],
        correct_index=1,
        explanation="Гармонический ряд расходится.",
        created_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc),
    )
    text = format_quiz_text(quiz)
    assert "Квиз дня" in text
    assert "ряды" in text
    assert "B) нет" in text
    assert "Выбери вариант ответа" in text
    assert OPTION_LETTERS == ("A", "B", "C", "D")


def test_quiz_storage_voting_scoring_and_history(tmp_path):
    path = tmp_path / "quiz.json"
    store = QuizStorage(path)

    async def scenario():
        quiz = await store.create(topic="пределы", **_valid_quiz_payload())
        assert quiz.id == 1
        second = await store.create(topic="пределы", **_valid_quiz_payload())
        assert second.id == 2
        assert len(await store.recent_questions()) == 2

        result = await store.vote(quiz.id, 10, 1, "alice")
        assert result is not None
        loaded, first, correct = result
        assert first is True and correct is True
        assert loaded.answers == {10: 1}

        # повторный голос не меняет счёт
        again = await store.vote(quiz.id, 10, 0, "alice")
        assert again is not None
        _, first_again, correct_again = again
        assert first_again is False and correct_again is True

        wrong = await store.vote(quiz.id, 20, 3, "bob")
        assert wrong is not None and wrong[2] is False
        assert await store.vote(999, 10, 1, "alice") is None
        assert await store.vote(quiz.id, 10, 9, "alice") is None

        # перезагрузка с диска
        reloaded = QuizStorage(path)
        top = await reloaded.top()
        assert top == [("alice", 1, 1), ("bob", 0, 1)]
        recent = await reloaded.recent_questions()
        assert len(recent) == 2
        saved = await reloaded.get(quiz.id)
        assert saved is not None
        assert saved.answers == {10: 1, 20: 3}

    asyncio.run(scenario())


def test_pick_quiz_topic_uses_nearest_active_deadline_with_topic(monkeypatch):
    now = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)

    class FakeStorage:
        def __init__(self, items):
            self.items = items

        async def all(self):
            return self.items

    def make(deadline_id, topic, delta, expired=False):
        return Deadline(
            id=deadline_id,
            name=f"d{deadline_id}",
            expires_at=now + delta,
            punishment="p",
            created_at=now,
            expired_notified=expired,
            topic=topic,
        )

    deadlines = [
        make(1, "", timedelta(hours=1)),
        make(2, "пределы", timedelta(hours=5)),
        make(3, "интегралы", timedelta(hours=2)),
        make(4, "ряды", timedelta(hours=-1)),
        make(5, "диффуры", timedelta(hours=3), expired=True),
    ]
    monkeypatch.setattr(quiz_module, "now_local", lambda: now)
    monkeypatch.setattr(quiz_module, "storage", FakeStorage(deadlines))
    assert asyncio.run(pick_quiz_topic()) == "интегралы"

    monkeypatch.setattr(quiz_module, "storage", FakeStorage([make(6, "", timedelta(hours=1))]))
    assert asyncio.run(pick_quiz_topic()) is None
