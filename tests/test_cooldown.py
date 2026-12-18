from mathflow.bot import handlers


def test_saying_cooldown_per_chat():
    handlers._saying_last_request.clear()
    now = 1000.0
    assert handlers._saying_cooldown_left(chat_id=1, now=now) == 0

    handlers._saying_last_request[1] = now
    assert handlers._saying_cooldown_left(chat_id=1, now=now + 10) == 50
    assert handlers._saying_cooldown_left(chat_id=2, now=now + 10) == 0
    assert handlers._saying_cooldown_left(chat_id=1, now=now + 59.2) == 1
    assert handlers._saying_cooldown_left(chat_id=1, now=now + 60) == 0
    assert handlers._saying_cooldown_left(chat_id=1, now=now + 120) == 0
    handlers._saying_last_request.clear()
