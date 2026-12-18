from __future__ import annotations

import html
import logging
import random
import re
from dataclasses import dataclass
from urllib.parse import quote as urlquote

import aiohttp

logger = logging.getLogger(__name__)

API_URL = "https://ru.wikiquote.org/w/api.php"
CATEGORY_TITLE = "Категория:Философы по алфавиту"
PAGE_URL_PREFIX = "https://ru.wikiquote.org/wiki/"
HEADERS = {"User-Agent": "mathflow-tg-bot/0.2 (deadline bot)"}

_TABLE_RE = re.compile(r'<table[^>]*class="[^"]*\bq\b[^"]*"[^>]*>.*?</table>', re.S)
_P_RE = re.compile(r"<p[^>]*>(.*?)</p>", re.S)
_SUP_RE = re.compile(r"<sup[^>]*>.*?</sup>", re.S)
_BR_RE = re.compile(r"<br\s*/?>", re.I)
_TAG_RE = re.compile(r"<[^>]+>")
_REF_MARK_RE = re.compile(r"\[\d+\]")

MAX_PAGES = 2000
MAX_ATTEMPTS = 6


@dataclass
class Quote:
    text: str
    author: str
    url: str


FALLBACK_QUOTES = [
    Quote(
        text="Я знаю, что ничего не знаю.",
        author="Сократ",
        url="https://ru.wikiquote.org/wiki/Сократ",
    ),
    Quote(
        text="Мы то, что мы постоянно делаем. Совершенство, таким образом, не действие, а привычка.",
        author="Аристотель",
        url="https://ru.wikiquote.org/wiki/Аристотель",
    ),
    Quote(
        text="Жизнь коротка, путь искусства долог, удобный случай скоропроходящ, опыт обманчив, суждение трудно.",
        author="Гиппократ",
        url="https://ru.wikiquote.org/wiki/Гиппократ",
    ),
]


def _clean_html_fragment(fragment: str) -> str:
    fragment = _SUP_RE.sub("", fragment)
    fragment = _BR_RE.sub("\n", fragment)
    fragment = _TAG_RE.sub("", fragment)
    fragment = html.unescape(fragment).replace("\xa0", " ")
    fragment = _REF_MARK_RE.sub("", fragment)
    lines = [" ".join(line.split()) for line in fragment.splitlines()]
    return " ".join(line for line in lines if line).strip()


def extract_quotes_from_html(page_html: str) -> list[str]:
    quotes: list[str] = []
    for table_match in _TABLE_RE.finditer(page_html):
        paragraph = _P_RE.search(table_match.group(0))
        if not paragraph:
            continue
        text = _clean_html_fragment(paragraph.group(1))
        if 20 <= len(text) <= 1000:
            quotes.append(text)
    return quotes


def _page_url(title: str) -> str:
    return PAGE_URL_PREFIX + urlquote(title.replace(" ", "_"))


async def _fetch_category_titles(session: aiohttp.ClientSession) -> list[str]:
    titles: list[str] = []
    cmcontinue: str | None = None
    while len(titles) < MAX_PAGES:
        params = {
            "action": "query",
            "list": "categorymembers",
            "cmtitle": CATEGORY_TITLE,
            "cmnamespace": "0",
            "cmlimit": "500",
            "format": "json",
            "formatversion": "2",
        }
        if cmcontinue:
            params["cmcontinue"] = cmcontinue
        async with session.get(API_URL, params=params) as resp:
            resp.raise_for_status()
            data = await resp.json()
        members = data.get("query", {}).get("categorymembers", [])
        titles.extend(m["title"] for m in members if m.get("title"))
        cmcontinue = data.get("continue", {}).get("cmcontinue")
        if not cmcontinue:
            break
    return titles


async def _fetch_quote_from_page_title(session: aiohttp.ClientSession, title: str) -> list[str]:
    params = {
        "action": "parse",
        "page": title,
        "prop": "text",
        "format": "json",
        "formatversion": "2",
    }
    async with session.get(API_URL, params=params) as resp:
        resp.raise_for_status()
        data = await resp.json()
    page_html = data.get("parse", {}).get("text", "")
    return extract_quotes_from_html(page_html)


async def _fetch_random_quote_online() -> Quote:
    timeout = aiohttp.ClientTimeout(total=20)
    async with aiohttp.ClientSession(timeout=timeout, headers=HEADERS) as session:
        titles = await _fetch_category_titles(session)
        if not titles:
            raise RuntimeError("No philosophers found in Wikiquote category")
        attempts = min(MAX_ATTEMPTS, len(titles))
        for title in random.sample(titles, k=attempts):
            quotes = await _fetch_quote_from_page_title(session, title)
            if quotes:
                return Quote(
                    text=random.choice(quotes),
                    author=title,
                    url=_page_url(title),
                )
    raise RuntimeError("Could not extract a quote from random Wikiquote pages")


async def fetch_random_philosopher_quote() -> Quote:
    try:
        return await _fetch_random_quote_online()
    except Exception:
        logger.exception("Failed to fetch philosopher quote from Wikiquote; using fallback")
        return random.choice(FALLBACK_QUOTES)


def format_quote(quote: Quote) -> str:
    return f"📜 Цитата дня\n\n«{quote.text}»\n\n— {quote.author}\n{quote.url}"
