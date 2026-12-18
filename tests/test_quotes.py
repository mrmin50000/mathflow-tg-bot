import asyncio

from mathflow import quotes as quotes_module
from mathflow.quotes import (
    FALLBACK_QUOTES,
    Quote,
    extract_quotes_from_html,
    fetch_random_philosopher_quote,
    format_quote,
)

SAMPLE_HTML = """
<table class="q" cellspacing="0">
<tbody><tr class="q-text-bilingual">
<td><div class="poem">
<p><a href="/wiki/Test">Я знаю, что ничего не знаю</a>, но другие не знают и этого.<sup>[1]</sup></p>
</div></td>
</tr></tbody>
</table>
<table class="q">
<tbody><tr><td><div class="poem"><p>Вторая цитата философа для проверки парсинга.</p></div></td></tr></tbody>
</table>
"""


def test_extract_quotes_from_html():
    result = extract_quotes_from_html(SAMPLE_HTML)
    assert result == [
        "Я знаю, что ничего не знаю, но другие не знают и этого.",
        "Вторая цитата философа для проверки парсинга.",
    ]
    assert extract_quotes_from_html("<div>no quotes here</div>") == []


def test_format_quote():
    q = Quote(text="Мыслю, следовательно, существую.", author="Рене Декарт", url="https://example.test")
    assert format_quote(q) == (
        "📜 Цитата дня\n\n«Мыслю, следовательно, существую.»\n\n— Рене Декарт\nhttps://example.test"
    )


def test_fetch_falls_back_when_network_fails(monkeypatch):
    async def boom():
        raise RuntimeError("network down")

    monkeypatch.setattr(quotes_module, "_fetch_random_quote_online", boom)
    result = asyncio.run(fetch_random_philosopher_quote())
    assert result in FALLBACK_QUOTES
