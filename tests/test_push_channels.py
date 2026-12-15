"""Тесты подтверждения каналов, подписок и маршрутизации сообщений."""

import asyncio

import httpx
import pytest

from src.core.channel_store import ChannelRecord, ChannelStore
from src.core.push_channel import parse_envelope
from src.core.push_channels import ChannelConfirmError, ChannelService
from tests.signing import (
    ENDPOINT,
    PROVIDER_ID,
    PROVIDER_SENDER,
    install_verifier,
    sign_envelope,
)

install_verifier()

ENVELOPE = parse_envelope(
    sign_envelope(
        {
            "v": 2,
            "action": "push_channel_confirm",
            "provider": PROVIDER_ID,
            "endpoint": ENDPOINT,
            "payload": {
                "code": "djact_secret",
                "expires_at": None,
                "sender": PROVIDER_SENDER,
            },
        }
    )
)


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


def make_client(responses):
    """Создаёт httpx-клиент с очередью ответов и сохраняет запросы."""
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        """Отдаёт очередной ответ и запоминает запрос."""
        requests.append(request)
        response = responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    return httpx.AsyncClient(transport=httpx.MockTransport(handler)), requests


def ok_response(sender=PROVIDER_SENDER, topic="dj_1"):
    """Ответ confirm с топиком и совпадающим отправителем."""
    return httpx.Response(
        200,
        json={"detail": "Канал подтверждён.", "push_topic": topic, "sender": sender},
    )


def test_confirm_sends_only_code_and_creates_channel(tmp_path):
    """Confirm шлёт только код без JWT и сохраняет канал."""
    client, requests = make_client([ok_response()])
    push, store = FakePush(), ChannelStore(tmp_path / "push.json")
    service = ChannelService(push, store, client=client)

    record = asyncio.run(service.connect(ENVELOPE))

    assert record.topic == "dj_1"
    assert push.subscribed == ["dj_1"]
    assert requests[0].method == "POST"
    assert requests[0].url == httpx.URL(ENVELOPE.endpoint)
    assert "authorization" not in requests[0].headers
    assert b"djact_secret" in requests[0].content
    assert b"jwt" not in requests[0].content.lower()


def test_sender_mismatch_does_not_create_channel(tmp_path):
    """Расхождение sender между конвертом и ответом блокирует канал."""
    client, _ = make_client([ok_response(sender="Other App")])
    push, store = FakePush(), ChannelStore(tmp_path / "push.json")
    service = ChannelService(push, store, client=client)

    with pytest.raises(ChannelConfirmError, match="не совпадает"):
        asyncio.run(service.connect(ENVELOPE))
    assert store.channels() == []
    assert push.subscribed == []


def test_reconnect_unsubscribes_previous_topic(tmp_path):
    """При повторном подключении отправитель получает новый топик."""
    client, _ = make_client(
        [ok_response(topic="dj_old"), ok_response(topic="dj_new")]
    )
    push, store = FakePush(), ChannelStore(tmp_path / "push.json")
    service = ChannelService(push, store, client=client)

    asyncio.run(service.connect(ENVELOPE))
    asyncio.run(service.connect(ENVELOPE))

    assert push.unsubscribed == ["dj_old"]
    assert push.subscribed == ["dj_old", "dj_new"]
    assert store.get_by_topic("dj_old") is None


def test_confirm_retries_on_429_with_exponential_delay(tmp_path):
    """На 429 сервис повторяет confirm с экспоненциальной задержкой."""
    client, requests = make_client([httpx.Response(429), ok_response()])
    push, store = FakePush(), ChannelStore(tmp_path / "push.json")
    delays: list[float] = []

    async def fake_sleep(delay: float) -> None:
        """Собирает задержки без реального ожидания."""
        delays.append(delay)

    service = ChannelService(
        push, store, client=client, sleep=fake_sleep, max_attempts=3
    )
    record = asyncio.run(service.connect(ENVELOPE))

    assert record.topic == "dj_1"
    assert len(requests) == 2
    assert delays == [0.5]


def test_dns_failure_is_reported_with_host(tmp_path):
    """Ошибка разрешения хоста объясняется пользователю без намека на код."""
    client, requests = make_client(
        [httpx.ConnectError("[Errno 7] No address associated with hostname")]
    )
    push, store = FakePush(), ChannelStore(tmp_path / "push.json")
    service = ChannelService(push, store, client=client)

    with pytest.raises(ChannelConfirmError, match="не разрешается DNS"):
        asyncio.run(service.connect(ENVELOPE))
    assert len(requests) == 1


def test_bad_code_is_not_retried(tmp_path):
    """400 означает невалидный код: повторять запрос бессмысленно."""
    client, requests = make_client([httpx.Response(400)])
    push, store = FakePush(), ChannelStore(tmp_path / "push.json")
    service = ChannelService(push, store, client=client)

    with pytest.raises(ChannelConfirmError, match="Код недействителен"):
        asyncio.run(service.connect(ENVELOPE))
    assert len(requests) == 1


def make_message(topic="dj_1", sender="Daily Journal", task_id="7", deadline="14:30"):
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
    service = ChannelService(
        push, store, on_message=lambda message: received.append(message)
    )

    assert asyncio.run(service.handle_message(make_message())) is not None
    assert asyncio.run(service.handle_message(make_message())) is None
    assert asyncio.run(service.handle_message(make_message(topic="unknown"))) is None
    assert asyncio.run(service.handle_message(make_message(sender="Other"))) is None
    assert len(received) == 1
    assert received[0].title == "Напоминание — Daily Journal"
    assert received[0].source == "daily_journal"
    assert received[0].extra["event_id"] == "evt_42"
    assert store.history("dj_1")[0]["extra"]["event_id"] == "evt_42"
    assert len(store.history("dj_1")) == 1


def test_channel_disabled_removes_channel_and_history(tmp_path):
    """Data-only channel_disabled отписывает и полностью удаляет канал."""
    push, store = FakePush(), ChannelStore(tmp_path / "push.json")
    store.upsert(ChannelRecord(sender=PROVIDER_SENDER, provider_id=PROVIDER_ID, topic="dj_1"))
    store.add_message("dj_1", {"topic": "dj_1", "task_id": "7", "deadline": "14:30"})
    service = ChannelService(push, store)

    result = asyncio.run(
        service.handle_message(
            {
                "data": {
                    "type": "channel_disabled",
                    "v": "1",
                    "topic": "dj_1",
                    "sender": "Daily Journal",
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
    store.upsert(ChannelRecord(sender="Second App", topic="second_2"))
    service = ChannelService(push, store)

    asyncio.run(service.restore_subscriptions())

    assert push.subscribed == ["dj_1", "second_2"]


def test_multiple_independent_providers_are_kept_separate(tmp_path):
    """Несколько провайдеров сосуществуют и не перезаписывают друг друга."""
    push, store = FakePush(), ChannelStore(tmp_path / "push.json")
    store.upsert(
        ChannelRecord(sender=PROVIDER_SENDER, provider_id=PROVIDER_ID, topic="dj_1")
    )
    store.upsert(
        ChannelRecord(sender="mib-api-server", provider_id="api_server", topic="api_1")
    )
    service = ChannelService(push, store)

    first = asyncio.run(service.handle_message(make_message()))
    second = asyncio.run(
        service.handle_message(
            make_message(topic="api_1", sender="mib-api-server", task_id="8")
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
    store.upsert(
        ChannelRecord(sender=PROVIDER_SENDER, provider_id=PROVIDER_ID, topic="dj_1")
    )
    typed: list = []
    generic: list = []
    service = ChannelService(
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
