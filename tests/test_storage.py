import asyncio
from datetime import datetime, timedelta, timezone

from mathflow.storage import DeadlineStorage


def test_storage_roundtrip(tmp_path):
    path = tmp_path / "deadlines.json"
    store = DeadlineStorage(path)
    now = datetime.now(timezone.utc)

    async def scenario():
        d1 = await store.add(
            name="Math", expires_at=now + timedelta(days=1), punishment="p1", topic="интегралы"
        )
        d2 = await store.add(name="Physics", expires_at=now + timedelta(days=2), punishment="p2")
        assert [d.id for d in await store.all()] == [1, 2]

        reloaded = DeadlineStorage(path)
        items = await reloaded.all()
        assert [d.name for d in items] == ["Math", "Physics"]
        assert items[0].expires_at == now + timedelta(days=1)
        assert items[0].punishment == "p1"
        assert items[0].topic == "интегралы"
        assert items[1].topic == ""

        assert await reloaded.mark_expired(d1.id) is True
        assert (await reloaded.all())[0].expired_notified is True
        assert (await reloaded.all())[1].expired_notified is False

        assert await reloaded.delete(d2.id) is True
        assert [d.id for d in await reloaded.all()] == [1]
        assert await reloaded.delete(999) is False

    asyncio.run(scenario())


def test_storage_reads_old_deadlines_without_topic(tmp_path):
    import json

    path = tmp_path / "deadlines.json"
    now = datetime.now(timezone.utc)
    path.write_text(
        json.dumps(
            {
                "deadlines": [
                    {
                        "id": 1,
                        "name": "Старый",
                        "expires_at": (now + timedelta(days=1)).isoformat(),
                        "punishment": "p",
                        "created_at": now.isoformat(),
                        "expired_notified": False,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    store = DeadlineStorage(path)

    async def scenario():
        items = await store.all()
        assert len(items) == 1
        assert items[0].topic == ""

    asyncio.run(scenario())
