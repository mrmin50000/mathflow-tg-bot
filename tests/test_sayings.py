import asyncio

from mathflow import sayings as sayings_module
from mathflow.sayings import (
    FALLBACK_SAYING,
    SAYING_EXAMPLES,
    SAYING_PROMPT,
    build_saying_messages,
    clean_saying,
    format_saying,
    generate_saying,
)


def test_build_saying_messages_few_shot():
    messages = build_saying_messages()
    assert messages[0]["role"] == "system"
    assert len(messages) == 1 + 3 * 2 + 1
    user_messages = [m for m in messages if m["role"] == "user"]
    assistant_messages = [m for m in messages if m["role"] == "assistant"]
    assert all(m["content"] == SAYING_PROMPT for m in user_messages)
    assert [m["content"] for m in assistant_messages] == SAYING_EXAMPLES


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
