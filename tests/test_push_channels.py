"""Тесты подтверждения каналов, подписок и маршрутизации сообщений."""

import asyncio

import pytest

from src.core import push_channel
from src.core.channel_store import ChannelRecord, ChannelStore
from src.core.push_channel import parse_envelope
from src.core.push_channels import ChannelConfirmError, ChannelService
from tests.push_data import (
    PROVIDER_ID,
    PROVIDER_SENDER,
    ROOT_PUBLIC_KEY,
    ticket,
)

push_channel.ROOT_PUBLIC_KEY = ROOT_PUBLIC_KEY


@pytest.fixture(autouse=True)
def embedded_root(monkeypatch):
    """Подменяет вшитый root-ключ тестовым на время каждого теста."""
    monkeypatch.setattr(push_channel, "ROOT_PUBLIC_KEY", ROOT_PUBLIC_KEY)


ENVELOPE = parse_envelope(ticket())


class FakePush:
    """Заглушка SDK: запоминает подписки и отписки."""

    def __init__(self):
        """Создаёт пустые списки вызовов."""
        self.subscribed: list[str] = []
        self.unsubscribed: list[str] = []

    async def subscribe_topic(self, topic: str) -> None:
        """Записывает подписку на топик."""
        self.subscribed.append(topic)

    async def unsubscribe_topic(self, topic: str) -> None:
        """Записывает отписку от топика."""
        self.unsubscribed.append(topic)


async def confirm_ok(envelope, topic="dj_1", sender=PROVIDER_SENDER):
    """Имитирует подписанное подтверждение провайдера."""
    return {
        "provider": envelope.provider,
        "push_topic": topic,
        "sender": sender,
    }


def make_service(push, store, **kwargs):
    """Собирает ChannelService с подтверждением по умолчанию."""
    kwargs.setdefault("confirm", confirm_ok)
    return ChannelService(push, store, **kwargs)


def test_confirm_creates_channel_and_subscribes(tmp_path):
    """Подтверждение создаёт канал с providerId и подписывает на топик."""
    push, store = FakePush(), ChannelStore(tmp_path / "push.json")
    service = make_service(push, store)

    record = asyncio.run(service.connect(ENVELOPE))

    assert record.topic == "dj_1"
    assert record.provider_id == PROVIDER_ID
    assert record.sender == PROVIDER_SENDER
    assert push.subscribed == ["dj_1"]


def test_sender_mismatch_does_not_create_channel(tmp_path):
    """Пустое имя отправителя в подтверждении блокирует канал."""
    push, store = FakePush(), ChannelStore(tmp_path / "push.json")
    service = ChannelService(push, store, confirm=lambda envelope: confirm_ok(envelope, sender=""))

    with pytest.raises(ChannelConfirmError, match="нет топика или имени"):
        asyncio.run(service.connect(ENVELOPE))
    assert store.channels() == []
    assert push.subscribed == []


def test_reconnect_unsubscribes_previous_topic(tmp_path):
    """При повторном подключении провайдер получает новый топик."""
    push, store = FakePush(), ChannelStore(tmp_path / "push.json")
    responses = iter(["dj_old", "dj_new"])

    async def confirm(envelope):
        """Возвращает очередь топиков."""
        return await confirm_ok(envelope, topic=next(responses))

    service = ChannelService(push, store, confirm=confirm)
    asyncio.run(service.connect(ENVELOPE))
    asyncio.run(service.connect(ENVELOPE))

    assert push.unsubscribed == ["dj_old"]
    assert push.subscribed == ["dj_old", "dj_new"]
    assert store.get_by_topic("dj_old") is None


def test_missing_confirm_callback_is_reported(tmp_path):
    """Без подтверждения канал не создаётся."""
    push, store = FakePush(), ChannelStore(tmp_path / "push.json")
    service = ChannelService(push, store)
    with pytest.raises(ChannelConfirmError, match="не настроено"):
        asyncio.run(service.connect(ENVELOPE))


def make_message(topic="dj_1", sender=PROVIDER_SENDER, task_id="7", deadline="14:30"):
    """Собирает push от RuStore с notification и data."""
    return {
        "message_id": "m1",
        "title": "Напоминание — Daily Journal",
        "body": "Пора написать",
        "data": {
            "topic": topic,
            "sender": sender,
            "task_id": task_id,
            "type": "reminder",
            "source": "daily_journal",
            "event_id": "evt_42",
            "deadline": deadline,
            "is_late": "0",
        },
    }


def test_messages_are_filtered_and_deduplicated(tmp_path):
    """Сообщения идут только в свой канал и не дублируются."""
    push, store = FakePush(), ChannelStore(tmp_path / "push.json")
    store.upsert(ChannelRecord(sender=PROVIDER_SENDER, provider_id=PROVIDER_ID, topic="dj_1"))
    received = []
    service = make_service(push, store, on_message=lambda message: received.append(message))

    assert asyncio.run(service.handle_message(make_message())) is not None
    assert asyncio.run(service.handle_message(make_message())) is None
    assert asyncio.run(service.handle_message(make_message(topic="unknown"))) is None
    assert asyncio.run(service.handle_message(make_message(sender="Other"))) is None
    assert len(received) == 1
    assert received[0].source == "daily_journal"
    assert received[0].extra["event_id"] == "evt_42"
    assert store.history("dj_1")[0]["extra"]["event_id"] == "evt_42"
    assert len(store.history("dj_1")) == 1


def test_channel_disabled_removes_channel_and_history(tmp_path):
    """Data-only channel_disabled отписывает и полностью удаляет канал."""
    push, store = FakePush(), ChannelStore(tmp_path / "push.json")
    store.upsert(ChannelRecord(sender=PROVIDER_SENDER, provider_id=PROVIDER_ID, topic="dj_1"))
    store.add_message("dj_1", {"topic": "dj_1", "task_id": "7", "deadline": "14:30"})
    service = make_service(push, store)

    result = asyncio.run(
        service.handle_message(
            {
                "data": {
                    "type": "channel_disabled",
                    "v": "1",
                    "topic": "dj_1",
                    "provider": PROVIDER_ID,
                }
            }
        )
    )

    assert result is None
    assert push.unsubscribed == ["dj_1"]
    assert store.channels() == []
    assert store.history("dj_1") == []


def test_restore_subscribes_all_active_channels(tmp_path):
    """При запуске переподписываются все сохранённые активные каналы."""
    push, store = FakePush(), ChannelStore(tmp_path / "push.json")
    store.upsert(ChannelRecord(sender=PROVIDER_SENDER, provider_id=PROVIDER_ID, topic="dj_1"))
    store.upsert(ChannelRecord(sender="API", provider_id="api_server", topic="api_1"))
    service = make_service(push, store)

    asyncio.run(service.restore_subscriptions())

    assert push.subscribed == ["dj_1", "api_1"]


def test_restored_subscription_receives_and_deduplicates_messages(tmp_path):
    """После переустановки восстановленный канал продолжает принимать push в тот же топик."""
    push, store = FakePush(), ChannelStore(tmp_path / "push.json")
    service = make_service(push, store)
    asyncio.run(service.connect(ENVELOPE))
    assert asyncio.run(service.handle_message(make_message(task_id="1"))) is not None

    push2 = FakePush()
    store2 = ChannelStore(tmp_path / "push.json")
    service2 = make_service(push2, store2)
    asyncio.run(service2.restore_subscriptions())
    assert push2.subscribed == ["dj_1"]
    assert len(store2.history("dj_1")) == 1

    assert asyncio.run(service2.handle_message(make_message(task_id="1"))) is None
    assert asyncio.run(service2.handle_message(make_message(task_id="2"))) is not None
    assert len(store2.history("dj_1")) == 2


def test_multiple_independent_providers_are_kept_separate(tmp_path):
    """Несколько провайдеров сосуществуют и не перезаписывают друг друга."""
    push, store = FakePush(), ChannelStore(tmp_path / "push.json")
    store.upsert(ChannelRecord(sender=PROVIDER_SENDER, provider_id=PROVIDER_ID, topic="dj_1"))
    store.upsert(ChannelRecord(sender="API", provider_id="api_server", topic="api_1"))
    service = make_service(push, store)

    first = asyncio.run(service.handle_message(make_message()))
    second = asyncio.run(
        service.handle_message(
            make_message(topic="api_1", sender="API", task_id="8")
        )
    )

    assert first is not None and second is not None
    assert {channel.provider_id for channel in store.channels()} == {
        PROVIDER_ID,
        "api_server",
    }
    assert len(store.history("dj_1")) == 1
    assert len(store.history("api_1")) == 1


def test_handlers_are_dispatched_by_type_with_generic_fallback(tmp_path):
    """Обработчик по type получает событие, неизвестный тип идёт в fallback."""
    push, store = FakePush(), ChannelStore(tmp_path / "push.json")
    store.upsert(ChannelRecord(sender=PROVIDER_SENDER, provider_id=PROVIDER_ID, topic="dj_1"))
    typed: list = []
    generic: list = []
    service = make_service(
        push, store, on_message=lambda message: generic.append(message)
    )
    service.register_handler("reminder", lambda message: typed.append(message))

    asyncio.run(service.handle_message(make_message()))
    unknown = make_message(task_id="9")
    unknown["data"]["type"] = "brand_new_type"
    asyncio.run(service.handle_message(unknown))

    assert len(typed) == 1
    assert len(generic) == 1
    assert generic[0].type == "brand_new_type"


def test_confirm_error_detail_is_not_lost(tmp_path):
    """Код и текст ошибки провайдера доходят до ChannelConfirmError."""
    from src.core.identity import IdentityRequestError

    push, store = FakePush(), ChannelStore(tmp_path / "push.json")

    async def denied(envelope):
        """Имитирует отказ провайдера."""
        raise IdentityRequestError(
            "device_not_allowed", "Устройство не доверенное", 403
        )

    service = ChannelService(push, store, confirm=denied)
    with pytest.raises(ChannelConfirmError) as raised:
        asyncio.run(service.connect(ENVELOPE))

    assert str(raised.value) == "Устройство не доверенное"
    assert raised.value.code == "device_not_allowed"
    assert raised.value.detail == "Устройство не доверенное"
    assert store.channels() == []
    assert push.subscribed == []
