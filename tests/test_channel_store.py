"""Тесты локального хранилища каналов и истории сообщений в SQLite."""

import json
import sqlite3

from src.core.channel_store import ChannelRecord, ChannelStore


def make_store(tmp_path):
    """Создаёт хранилище во временном каталоге теста."""
    return ChannelStore(tmp_path / "push_channels.json")


def test_channels_survive_reload(tmp_path):
    """Каналы сохраняются в SQLite и читаются заново в том же виде."""
    store = make_store(tmp_path)
    store.upsert(ChannelRecord(sender="Daily Journal", provider_id="daily_journal", topic="dj_1"))
    reloaded = make_store(tmp_path)
    channels = reloaded.channels()
    assert len(channels) == 1
    assert channels[0].sender == "Daily Journal"
    assert channels[0].topic == "dj_1"
    assert channels[0].status == "active"


def test_upsert_keeps_history_on_new_topic(tmp_path):
    """Повторное подключение того же провайдера переносит историю на новый топик."""
    store = make_store(tmp_path)
    first = ChannelRecord(sender="Daily Journal", provider_id="daily_journal", topic="dj_old")
    store.upsert(first)
    store.add_message("dj_old", {"topic": "dj_old", "task_id": "1", "deadline": ""})

    old_topic = store.upsert(
        ChannelRecord(sender="Daily Journal", provider_id="daily_journal", topic="dj_new")
    )
    assert old_topic == "dj_old"
    assert store.get_by_topic("dj_old") is None
    assert store.history("dj_old") == []
    assert store.get_by_topic("dj_new") is not None
    assert len(store.history("dj_new")) == 1
    assert store.history("dj_new")[0]["task_id"] == "1"
    assert store.history("dj_new")[0]["id"] == store.message_id(
        "dj_new", {"task_id": "1", "deadline": ""}
    )
    assert not store.add_message(
        "dj_new", {"topic": "dj_new", "task_id": "1", "deadline": ""}
    )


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
    store.upsert(ChannelRecord(sender="Daily Journal", provider_id="daily_journal", topic="dj_1"))
    store.add_message("dj_1", {"topic": "dj_1", "task_id": "1", "deadline": ""})
    removed = store.remove("dj_1")
    assert removed is not None
    assert store.channels() == []
    assert store.history("dj_1") == []


def test_legacy_channels_without_provider_are_not_migrated(tmp_path):
    """Каналы старого формата v:1 при миграции отбрасываются."""
    path = tmp_path / "push_channels.json"
    path.write_text(
        '{"channels": [{"sender": "Daily Journal", "topic": "dj_old"}],'
        ' "messages": {"dj_old": [{"task_id": "1"}]}}',
        encoding="utf-8",
    )
    reloaded = ChannelStore(path)
    assert reloaded.channels() == []
    assert reloaded.history("dj_old") == []


def test_migration_imports_channels_and_history_once(tmp_path):
    """Из push_channels.json каналы и история переносятся один раз."""
    path = tmp_path / "push_channels.json"
    path.write_text(
        json.dumps(
            {
                "channels": [
                    {
                        "providerId": "daily_journal",
                        "sender": "Daily Journal",
                        "topic": "dj_1",
                        "status": "active",
                        "createdAt": "2026-12-31T10:00:00+00:00",
                    }
                ],
                "messages": {
                    "dj_1": [
                        {
                            "topic": "dj_1",
                            "task_id": "42",
                            "deadline": "2026-12-31 12:00",
                            "title": "Напоминание",
                            "body": "Текст",
                        }
                    ]
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    store = ChannelStore(path)
    assert len(store.channels()) == 1
    assert len(store.history("dj_1")) == 1
    assert store.history("dj_1")[0]["title"] == "Напоминание"
    assert path.with_name("push_channels.json.migrated").is_file()

    # Повторное открытие не дублирует данные и не импортирует JSON заново
    reloaded = ChannelStore(path)
    assert len(reloaded.channels()) == 1
    assert len(reloaded.history("dj_1")) == 1


def test_upsert_replaces_same_provider_not_other(tmp_path):
    """Повторное подключение меняет только канал этого провайдера."""
    store = make_store(tmp_path)
    store.upsert(ChannelRecord(sender="Daily Journal", provider_id="dj", topic="dj_1"))
    store.upsert(ChannelRecord(sender="API", provider_id="api", topic="api_1"))

    old_topic = store.upsert(
        ChannelRecord(sender="Daily Journal", provider_id="dj", topic="dj_2")
    )

    assert old_topic == "dj_1"
    assert {channel.provider_id for channel in store.channels()} == {"dj", "api"}
    assert store.get_by_provider("dj").topic == "dj_2"


def test_history_survives_reinstall_and_reattaches_on_reconnect(tmp_path):
    """После очистки каналов история остаётся и привязывается к новому топику."""
    store = make_store(tmp_path)
    store.upsert(ChannelRecord(sender="Daily Journal", provider_id="daily_journal", topic="dj_1"))
    store.add_message("dj_1", {"topic": "dj_1", "task_id": "7", "deadline": ""})

    # Имитация переустановки: приватный реестр каналов пуст, файл БД на месте
    with sqlite3.connect(store.path) as conn:
        conn.execute("DELETE FROM channels")
    assert store.channels() == []
    assert len(store.history("dj_1")) == 1

    store.upsert(
        ChannelRecord(sender="Daily Journal", provider_id="daily_journal", topic="dj_2")
    )
    assert len(store.history("dj_2")) == 1
    assert store.history("dj_2")[0]["task_id"] == "7"


def test_reinstall_reattaches_messages_with_provider_in_extra(tmp_path):
    """После переустановки история привязывается даже при пустом provider_id."""
    store = make_store(tmp_path)
    with sqlite3.connect(store.path) as conn:
        conn.execute(
            "INSERT INTO messages (id, topic, provider_id, sender, task_id, "
            "deadline, type, title, body, received_at, extra_json) "
            "VALUES ('m1', 'dj_old', '', 'Daily Journal', '9', '', 'reminder', "
            "'Напоминание', 'Текст', '2026-12-31T10:00:00+00:00', "
            "'{\"provider\": \"daily_journal\"}')"
        )

    store.upsert(
        ChannelRecord(
            sender="Daily Journal", provider_id="daily_journal", topic="dj_new"
        )
    )
    history = store.history("dj_new")
    assert len(history) == 1
    assert history[0]["task_id"] == "9"
    assert history[0]["provider_id"] == "daily_journal"


def test_delete_message_and_clear_topic(tmp_path):
    """Сообщения удаляются по ID или целиком по топику."""
    store = make_store(tmp_path)
    store.add_message("dj_1", {"topic": "dj_1", "task_id": "1", "deadline": ""})
    store.add_message("dj_1", {"topic": "dj_1", "task_id": "2", "deadline": ""})
    item = store.history("dj_1")[0]

    assert store.get_message(item["id"])["task_id"] == item["task_id"]
    assert store.delete_message(item["id"]) is True
    assert len(store.history("dj_1")) == 1

    assert store.clear_topic("dj_1") == 1
    assert store.history("dj_1") == []
