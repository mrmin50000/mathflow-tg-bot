import asyncio

from mathflow.saying_storage import SayingStorage


def test_saying_storage_votes_roundtrip(tmp_path):
    path = tmp_path / "sayings.json"
    store = SayingStorage(path)

    async def scenario():
        first = await store.add("Первая поговорка")
        second = await store.add("Вторая поговорка")
        assert first.id == 1
        assert second.id == 2

        updated = await store.vote(first.id, 100, "like")
        assert updated is not None
        assert updated.likes == 1
        assert updated.dislikes == 0

        updated = await store.vote(first.id, 101, "like")
        assert updated is not None and updated.likes == 2

        updated = await store.vote(first.id, 101, "dislike")
        assert updated is not None
        assert updated.likes == 1
        assert updated.dislikes == 1

        reloaded = SayingStorage(path)
        items = await reloaded.all()
        assert [s.text for s in items] == ["Первая поговорка", "Вторая поговорка"]
        assert items[0].votes == {100: "like", 101: "dislike"}
        assert await reloaded.vote(999, 100, "like") is None
        assert await reloaded.vote(first.id, 100, "bad") is None

    asyncio.run(scenario())
