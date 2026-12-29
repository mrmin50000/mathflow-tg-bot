import asyncio

from mathflow import drill
from mathflow.drill import (
    DrillSession,
    DrillTask,
    _parse_tasks,
    answers_equal_fallback,
    build_drill_messages,
    check_drill_answer,
    format_summary,
    format_task_text,
    generate_drill_tasks,
    normalize_answer,
)


def _tasks_payload():
    return [
        {"problem": "Найди производную x^2", "answer": "2x", "hint": "степень", "solution": "(x^2)' = 2x"},
        {"problem": "Вычисли lim x->0 sin(x)/x", "answer": "1", "hint": "замечательный предел", "solution": "равен 1"},
        {"problem": "Интеграл от 2x dx", "answer": "x^2 + C", "hint": "степенная", "solution": "x^2 + C"},
    ]


def test_parse_tasks_valid_and_invalid():
    tasks = _parse_tasks(_tasks_payload())
    assert tasks is not None and len(tasks) == 3
    assert tasks[0].answer == "2x"

    assert _parse_tasks(_tasks_payload()[:2]) is None  # нужно ровно 3
    assert _parse_tasks({"tasks": _tasks_payload()}) is not None
    assert _parse_tasks([{"problem": "p", "answer": ""}, *_tasks_payload()[1:]]) is None
    assert _parse_tasks("nope") is None


def test_build_drill_messages_contains_topic_and_level():
    messages = build_drill_messages("интегралы", "сложный")
    assert "интегралы" in messages[1]["content"]
    assert "сложный" in messages[1]["content"]


def test_answer_normalization_fallback():
    assert normalize_answer(" x^2 / 2 + C ") == "x^2/2+c"
    assert answers_equal_fallback("x^2 + C", "X^2 + c")
    assert not answers_equal_fallback("2x", "x^2")


def test_check_answer_uses_model_for_equivalent_forms(monkeypatch):
    task = DrillTask(problem="Интеграл 2x dx", answer="x^2 + C")

    async def fake_chat(messages, **kwargs):
        return '{"correct": true, "comment": "эквивалентная запись"}'

    monkeypatch.setattr(drill, "chat_completion", fake_chat)
    correct, comment = asyncio.run(check_drill_answer(task, "0.5*2*x^2 + C"))
    assert correct is True
    assert "эквивалентная" in comment


def test_check_answer_falls_back_to_false_on_api_failure(monkeypatch):
    task = DrillTask(problem="p", answer="2x")

    async def fake_chat(messages, **kwargs):
        return None

    monkeypatch.setattr(drill, "chat_completion", fake_chat)
    correct, comment = asyncio.run(check_drill_answer(task, "3x"))
    assert correct is False
    assert comment == ""


def test_check_answer_exact_match_skips_model(monkeypatch):
    task = DrillTask(problem="p", answer="2x")
    called = False

    async def fake_chat(messages, **kwargs):
        nonlocal called
        called = True
        return '{"correct": false}'

    monkeypatch.setattr(drill, "chat_completion", fake_chat)
    correct, _ = asyncio.run(check_drill_answer(task, " 2X "))
    assert correct is True
    assert called is False


def test_generate_drill_tasks_retries_on_bad_json(monkeypatch):
    responses = iter(["not json", "```json\n" + __import__("json").dumps(_tasks_payload()) + "\n```"])

    async def fake_chat(messages, **kwargs):
        return next(responses)

    monkeypatch.setattr(drill, "chat_completion", fake_chat)
    tasks = asyncio.run(generate_drill_tasks("интегралы", "средний"))
    assert tasks is not None and len(tasks) == 3


def test_format_task_and_summary():
    session = DrillSession(
        chat_id=1,
        user_id=2,
        topic="интегралы",
        level="средний",
        tasks=[DrillTask(problem="Реши 1+1", answer="2")],
    )
    text = format_task_text(session)
    assert "Задача 1/1" in text
    assert "Реши 1+1" in text
    session.correct = 1
    session.skipped = 1
    summary = format_summary(session)
    assert "Верно: 1 из 1" in summary
    assert "Пропущено: 1" in summary
