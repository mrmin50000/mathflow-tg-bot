import asyncio

from mathflow.ai import chat_completion, extract_json
from mathflow.config import settings as app_settings


def test_extract_json_plain_and_fenced():
    assert extract_json('{"a": 1}') == {"a": 1}
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('Вот ответ: [1, 2, 3] — готово') == [1, 2, 3]
    assert extract_json('{"question": "q", "options": ["a", "b"]}')["options"] == ["a", "b"]
    assert extract_json("no json here") is None
    assert extract_json("") is None
    assert extract_json(None) is None


def test_chat_completion_without_api_key(monkeypatch):
    monkeypatch.setattr(app_settings, "opencode_api_key", "")
    result = asyncio.run(chat_completion([{"role": "user", "content": "hi"}]))
    assert result is None
