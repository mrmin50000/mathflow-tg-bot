import asyncio

from datetime import datetime, timezone

from mathflow import sayings as sayings_module
from mathflow.saying_storage import Saying
from mathflow.sayings import (
    FALLBACK_SAYING,
    SAYING_EXAMPLES,
    SAYING_PROMPT,
    build_saying_messages,
    clean_saying,
    format_saying,
    generate_saying,
    select_feedback_examples,
)


def test_build_saying_messages_few_shot():
    messages = build_saying_messages()
    assert messages[0]["role"] == "system"
    assert len(messages) == 1 + len(SAYING_EXAMPLES) * 2 + 1
    user_messages = [m for m in messages if m["role"] == "user"]
    assistant_messages = [m for m in messages if m["role"] == "assistant"]
    assert all(m["content"] == SAYING_PROMPT for m in user_messages)
    assert [m["content"] for m in assistant_messages] == SAYING_EXAMPLES


def test_build_saying_messages_includes_feedback():
    messages = build_saying_messages(liked=["Хорошая поговорка"], disliked=["Плохая поговорка"])
    system = messages[0]["content"]
    assert "Пользователям понравились" in system
    assert "Хорошая поговорка" in system
    assert "Пользователям НЕ понравились" in system
    assert "Плохая поговорка" in system


def test_select_feedback_examples():
    now = datetime.now(timezone.utc)
    sayings = [
        Saying(id=1, text="like me", created_at=now, votes={1: "like", 2: "like"}),
        Saying(id=2, text="dislike me", created_at=now, votes={1: "dislike"}),
        Saying(id=3, text="tie", created_at=now, votes={1: "like", 2: "dislike"}),
        Saying(id=4, text="no votes", created_at=now),
    ]
    liked, disliked = select_feedback_examples(sayings)
    assert liked == ["like me"]
    assert disliked == ["dislike me"]

    many = [
        Saying(id=i, text=f"liked {i}", created_at=now, votes={1: "like"})
        for i in range(1, 26)
    ] + [
        Saying(id=100 + i, text=f"disliked {i}", created_at=now, votes={1: "dislike"})
        for i in range(1, 26)
    ]
    liked, disliked = select_feedback_examples(many)
    assert len(liked) == 20
    assert len(disliked) == 20
    assert liked[0] == "liked 6"
    assert liked[-1] == "liked 25"
    assert disliked[0] == "disliked 6"
    assert disliked[-1] == "disliked 25"


def test_clean_saying():
    assert clean_saying('«Бьюсь как хуй об ляжку»') == "Бьюсь как хуй об ляжку"
    assert clean_saying('Поговорка: "Ебарь, пекарь и аптекарь"\nпояснение') == "Ебарь, пекарь и аптекарь"
    assert clean_saying("  - Извержение вулкана на залупе таракана  ") == "Извержение вулкана на залупе таракана"
    assert clean_saying("") == ""
    assert len(clean_saying("а" * 300)) == 200


def test_format_saying():
    assert format_saying("Бьюсь как хуй об ляжку") == "🗣 Поговорка дня\n\n«Бьюсь как хуй об ляжку»"


def test_generate_saying_fallback_without_api_key(monkeypatch):
    monkeypatch.setattr(sayings_module.settings, "opencode_api_key", "")
    assert asyncio.run(generate_saying()) == FALLBACK_SAYING
