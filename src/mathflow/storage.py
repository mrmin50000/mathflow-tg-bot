from __future__ import annotations

import asyncio
import json
import logging
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from mathflow.config import settings

logger = logging.getLogger(__name__)


@dataclass
class Deadline:
    id: int
    name: str
    expires_at: datetime
    punishment: str
    created_at: datetime
    expired_notified: bool = False
    topic: str = ""

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "expires_at": self.expires_at.isoformat(),
            "punishment": self.punishment,
            "created_at": self.created_at.isoformat(),
            "expired_notified": self.expired_notified,
            "topic": self.topic,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Deadline:
        return cls(
            id=int(data["id"]),
            name=str(data["name"]),
            expires_at=datetime.fromisoformat(data["expires_at"]),
            punishment=str(data.get("punishment", "")),
            created_at=datetime.fromisoformat(data["created_at"]),
            expired_notified=bool(data.get("expired_notified", False)),
            topic=str(data.get("topic", "")),
        )


class DeadlineStorage:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path or settings.data_file)
        self._lock = asyncio.Lock()

    def _load_unlocked(self) -> list[Deadline]:
        if not self.path.exists():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            items = raw.get("deadlines", []) if isinstance(raw, dict) else []
            result: list[Deadline] = []
            for item in items:
                try:
                    result.append(Deadline.from_dict(item))
                except Exception:
                    logger.warning("Skipping malformed deadline record: %r", item)
            return result
        except Exception:
            logger.exception("Failed to read deadlines file %s", self.path)
            return []

    def _save_unlocked(self, deadlines: list[Deadline]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"deadlines": [d.to_dict() for d in deadlines]}
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    async def all(self) -> list[Deadline]:
        async with self._lock:
            return self._load_unlocked()

    async def add(
        self, *, name: str, expires_at: datetime, punishment: str, topic: str = ""
    ) -> Deadline:
        async with self._lock:
            items = self._load_unlocked()
            new_id = max((d.id for d in items), default=0) + 1
            deadline = Deadline(
                id=new_id,
                name=name,
                expires_at=expires_at,
                punishment=punishment,
                created_at=datetime.now(timezone.utc),
                topic=topic,
            )
            items.append(deadline)
            self._save_unlocked(items)
            return deadline

    async def delete(self, deadline_id: int) -> bool:
        async with self._lock:
            items = self._load_unlocked()
            remaining = [d for d in items if d.id != deadline_id]
            if len(remaining) == len(items):
                return False
            self._save_unlocked(remaining)
            return True

    async def mark_expired(self, deadline_id: int) -> bool:
        async with self._lock:
            items = self._load_unlocked()
            found = False
            for deadline in items:
                if deadline.id == deadline_id:
                    deadline.expired_notified = True
                    found = True
            if found:
                self._save_unlocked(items)
            return found


storage = DeadlineStorage()
