"""Тесты подтверждения каналов, подписок и маршрутизации сообщений."""

import asyncio

import httpx
import pytest

from src.core.channel_store import ChannelRecord, ChannelStore
from src.core.push_channel import parse_envelope
from src.core.push_channels import ChannelConfirmError, ChannelService
from tests.signing import install_verifier, sign_envelope

install_verifier()

ENVELOPE = parse_envelope(
    sign_envelope(
        {
            "v": 1,
            "action": "push_channel_confirm",
            "endpoint": "https://194.58.223.7/users/api/v1/push-channel/confirm/",
            "payload": {
                "code": "djact_secret",
                "expires_at": None,
                "sender": "Daily Journal",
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


def ok_response(sender="Daily Journal", topic="dj_1"):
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
            "deadline": deadline,
            "is_late": "0",
        },
    }


def test_messages_are_filtered_and_deduplicated(tmp_path):
    """Сообщения идут только в свой канал и не дублируются."""
    push, store = FakePush(), ChannelStore(tmp_path / "push.json")
    store.upsert(ChannelRecord(sender="Daily Journal", topic="dj_1"))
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
    assert len(store.history("dj_1")) == 1


def test_channel_disabled_removes_channel_and_history(tmp_path):
    """Data-only channel_disabled отписывает и полностью удаляет канал."""
    push, store = FakePush(), ChannelStore(tmp_path / "push.json")
    store.upsert(ChannelRecord(sender="Daily Journal", topic="dj_1"))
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
    store.upsert(ChannelRecord(sender="Daily Journal", topic="dj_1"))
    store.upsert(ChannelRecord(sender="Second App", topic="second_2"))
    service = ChannelService(push, store)

    asyncio.run(service.restore_subscriptions())

    assert push.subscribed == ["dj_1", "second_2"]
