from __future__ import annotations

import asyncio
import json
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from mathflow.config import settings

logger = logging.getLogger(__name__)


@dataclass
class Saying:
    id: int
    text: str
    created_at: datetime
    votes: dict[int, str] = field(default_factory=dict)

    @property
    def likes(self) -> int:
        return sum(1 for vote in self.votes.values() if vote == "like")

    @property
    def dislikes(self) -> int:
        return sum(1 for vote in self.votes.values() if vote == "dislike")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "text": self.text,
            "created_at": self.created_at.isoformat(),
            "votes": {str(user_id): vote for user_id, vote in self.votes.items()},
        }

    @classmethod
    def from_dict(cls, data: dict) -> Saying:
        votes: dict[int, str] = {}
        raw_votes = data.get("votes") or {}
        if isinstance(raw_votes, dict):
            for raw_user_id, vote in raw_votes.items():
                if vote not in ("like", "dislike"):
                    continue
                try:
                    votes[int(raw_user_id)] = vote
                except (TypeError, ValueError):
                    continue
        return cls(
            id=int(data["id"]),
            text=str(data["text"]),
            created_at=datetime.fromisoformat(data["created_at"]),
            votes=votes,
        )


class SayingStorage:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path or settings.sayings_file)
        self._lock = asyncio.Lock()

    def _load_unlocked(self) -> list[Saying]:
        if not self.path.exists():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            items = raw.get("sayings", []) if isinstance(raw, dict) else []
            result: list[Saying] = []
            for item in items:
                try:
                    result.append(Saying.from_dict(item))
                except Exception:
                    logger.warning("Skipping malformed saying record: %r", item)
            return result
        except Exception:
            logger.exception("Failed to read sayings file %s", self.path)
            return []

    def _save_unlocked(self, sayings: list[Saying]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"sayings": [s.to_dict() for s in sayings]}
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    async def all(self) -> list[Saying]:
        async with self._lock:
            return self._load_unlocked()

    async def add(self, text: str) -> Saying:
        async with self._lock:
            items = self._load_unlocked()
            new_id = max((s.id for s in items), default=0) + 1
            saying = Saying(
                id=new_id,
                text=text,
                created_at=datetime.now(timezone.utc),
            )
            items.append(saying)
            self._save_unlocked(items)
            return saying

    async def get(self, saying_id: int) -> Saying | None:
        async with self._lock:
            for saying in self._load_unlocked():
                if saying.id == saying_id:
                    return saying
            return None

    async def vote(self, saying_id: int, user_id: int, value: str) -> Saying | None:
        if value not in ("like", "dislike"):
            return None
        async with self._lock:
            items = self._load_unlocked()
            for saying in items:
                if saying.id == saying_id:
                    saying.votes[user_id] = value
                    self._save_unlocked(items)
                    return saying
            return None


saying_storage = SayingStorage()
