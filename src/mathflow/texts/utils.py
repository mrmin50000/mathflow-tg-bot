from html import escape


def h(text: str | None) -> str:
    return escape(text or "")
