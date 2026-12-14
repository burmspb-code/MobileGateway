"""Тесты локального хранилища каналов и истории сообщений."""

from src.core.channel_store import ChannelRecord, ChannelStore


def make_store(tmp_path):
    """Создаёт хранилище во временном каталоге теста."""
    return ChannelStore(tmp_path / "push_channels.json")


def test_channels_survive_reload(tmp_path):
    """Каналы сохраняются в JSON и читаются заново в том же виде."""
    store = make_store(tmp_path)
    store.upsert(ChannelRecord(sender="Daily Journal", topic="dj_1"))
    reloaded = make_store(tmp_path)
    channels = reloaded.channels()
    assert len(channels) == 1
    assert channels[0].sender == "Daily Journal"
    assert channels[0].topic == "dj_1"
    assert channels[0].status == "active"


def test_upsert_returns_old_topic_and_removes_its_history(tmp_path):
    """Повторное подключение того же sender возвращает старый топик для отписки."""
    store = make_store(tmp_path)
    first = ChannelRecord(sender="Daily Journal", topic="dj_old")
    store.upsert(first)
    store.add_message("dj_old", {"topic": "dj_old", "task_id": "1", "deadline": ""})

    old_topic = store.upsert(ChannelRecord(sender="Daily Journal", topic="dj_new"))
    assert old_topic == "dj_old"
    assert store.get_by_topic("dj_old") is None
    assert store.history("dj_old") == []
    assert store.get_by_topic("dj_new") is not None


def test_messages_are_deduplicated_by_topic_task_and_deadline(tmp_path):
    """Одинаковое напоминание не попадает в историю дважды."""
    store = make_store(tmp_path)
    message = {
        "topic": "dj_1",
        "sender": "Daily Journal",
        "task_id": "42",
        "deadline": "2026-12-12 14:30",
        "type": "reminder",
    }
    assert store.add_message("dj_1", message)
    assert not store.add_message("dj_1", message)
    changed = {**message, "deadline": "2026-12-12 15:00"}
    assert store.add_message("dj_1", changed)
    assert len(store.history("dj_1")) == 2
    assert store.history("dj_1")[0]["deadline"] == "2026-12-12 15:00"


def test_remove_clears_channel_and_history(tmp_path):
    """Удаление канала убирает и всю историю сообщений."""
    store = make_store(tmp_path)
    store.upsert(ChannelRecord(sender="Daily Journal", topic="dj_1"))
    store.add_message("dj_1", {"topic": "dj_1", "task_id": "1", "deadline": ""})
    removed = store.remove("dj_1")
    assert removed is not None
    assert store.channels() == []
    assert store.history("dj_1") == []
