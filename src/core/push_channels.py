"""Подтверждение каналов RuStore, подписка на топики и маршрутизация push."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from urllib.parse import urlparse

import httpx

from src.core.channel_store import ChannelRecord, ChannelStore
from src.core.push import Push
from src.core.push_channel import PushChannelEnvelope

DEFAULT_MAX_ATTEMPTS = 3
"""Сколько раз повторяем confirm при временных ошибках."""

RETRYABLE_STATUSES = frozenset({429, 500, 502, 503, 504})
"""Ответы сервера, при которых имеет смысл повторить запрос."""

ChannelsCallback = Callable[[list[ChannelRecord]], None]
MessageCallback = Callable[["ChannelMessage"], None]
"""Обработчик сообщения: используется и для конкретного `type`, и как fallback."""


class ChannelConfirmError(Exception):
    """Сервер не подтвердил код активации канала."""


@dataclass(frozen=True)
class ChannelMessage:
    """Проверенное уведомление, относящееся к сохранённому каналу."""

    topic: str
    """Топик канала, единственный признак источника сообщения."""

    sender: str
    """Имя отправителя из data; должно совпадать с каналом."""

    task_id: str
    """Идентификатор задачи отправителя."""

    type: str
    """Класс события: reminder, health, info; channel_disabled зарезервирован."""

    source: str = ""
    """Конкретный модуль-источник: camera, health, monitoring и другие."""

    extra: dict = field(default_factory=dict)
    """Неизвестные поля data, которые не теряются при сохранении."""

    deadline: str = ""
    """Срок задачи в формате отправителя."""

    is_late: str = ""
    """Признак просроченного напоминания."""

    title: str = ""
    """Заголовок системного уведомления."""

    body: str = ""
    """Текст системного уведомления."""

    @classmethod
    def from_data(cls, data: dict, payload: dict | None = None) -> ChannelMessage | None:
        """Собирает сообщение из строковых полей data, если они обязательны."""
        required = ("topic", "sender", "task_id", "type")
        values: dict[str, str] = {}
        for key in required:
            value = data.get(key)
            if not isinstance(value, str) or not value.strip():
                return None
            values[key] = value.strip()
        outer = payload or {}
        notification = outer.get("notification") or {}
        title = notification.get("title") or outer.get("title") or ""
        body = notification.get("body") or outer.get("body") or ""
        known = {
            "topic",
            "sender",
            "task_id",
            "type",
            "source",
            "deadline",
            "is_late",
            "v",
        }
        extra = {
            key: str(value) for key, value in data.items() if key not in known
        }
        return cls(
            topic=values["topic"],
            sender=values["sender"],
            task_id=values["task_id"],
            type=values["type"],
            source=str(data.get("source", "") or ""),
            extra=extra,
            deadline=str(data.get("deadline", "") or ""),
            is_late=str(data.get("is_late", "") or ""),
            title=str(title),
            body=str(body),
        )

    def to_dict(self) -> dict:
        """Возвращает сообщение в виде словаря для истории и UI."""
        return {
            "topic": self.topic,
            "sender": self.sender,
            "task_id": self.task_id,
            "type": self.type,
            "source": self.source,
            "extra": dict(self.extra),
            "deadline": self.deadline,
            "is_late": self.is_late,
            "title": self.title,
            "body": self.body,
        }


class ChannelService:
    """Выполняет confirm, управляет подписками и фильтрует входящие push."""

    def __init__(
        self,
        push: Push,
        store: ChannelStore,
        *,
        on_channels: ChannelsCallback | None = None,
        on_message: MessageCallback | None = None,
        client: httpx.AsyncClient | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    ):
        """Создаёт сервис с внедряемыми колбэками и сетевым клиентом."""
        self.push = push
        self.store = store
        self._on_channels = on_channels
        self._on_message = on_message
        self._handlers: dict[str, MessageCallback] = {}
        self._client = client
        self._sleep = sleep
        self._max_attempts = max(1, max_attempts)

    def _notify_channels(self) -> None:
        """Сообщает UI, что список каналов изменился."""
        if self._on_channels is not None:
            self._on_channels(self.store.channels())

    def register_handler(self, message_type: str, handler: MessageCallback) -> None:
        """Регистрирует обработчик для класса события `type`."""
        self._handlers[message_type] = handler

    async def connect(self, envelope: PushChannelEnvelope) -> ChannelRecord:
        """Подтверждает конверт, подписывается и сохраняет новый канал."""
        response = await self._confirm(envelope)
        sender = str(response.get("sender", "") or "").strip()
        topic = str(response.get("push_topic", "") or "").strip()
        if sender != envelope.sender:
            raise ChannelConfirmError(
                "Отправитель в ответе не совпадает с QR/ссылкой — канал не создан"
            )
        if not topic:
            raise ChannelConfirmError("Сервер не вернул push_topic")

        old_topic = self.store.upsert(
            ChannelRecord(
                sender=sender,
                provider_id=envelope.provider,
                topic=topic,
                account_id=str(response.get("accountId", "") or ""),
            )
        )
        if old_topic and old_topic != topic:
            await self._unsubscribe(old_topic)
        await self._subscribe(topic)
        self._notify_channels()
        return self.store.get_by_topic(topic) or ChannelRecord(sender, topic)

    async def _confirm(self, envelope: PushChannelEnvelope) -> dict:
        """Отправляет код на endpoint с экспоненциальными повторами."""
        last_error = ""
        for attempt in range(self._max_attempts):
            try:
                response = await self._post(envelope)
            except httpx.HTTPError as error:
                last_error = str(error)
                host = urlparse(envelope.endpoint).hostname or ""
                if (
                    "No address associated with hostname" in last_error
                    or "nodename nor servname" in last_error
                ):
                    raise ChannelConfirmError(
                        f"Хост {host} не разрешается DNS — проверьте адрес endpoint "
                        "в QR/ссылке на сервере"
                    ) from error
            else:
                if response.status_code == 200:
                    try:
                        data = response.json()
                    except ValueError as error:
                        raise ChannelConfirmError(
                            "Сервер вернул некорректный JSON"
                        ) from error
                    if not isinstance(data, dict):
                        raise ChannelConfirmError("Ответ сервера не объект JSON")
                    return data
                if response.status_code == 400:
                    raise ChannelConfirmError(
                        "Код недействителен или отозван — запросите новый QR"
                    )
                last_error = f"HTTP {response.status_code}"
                if response.status_code not in RETRYABLE_STATUSES and response.status_code < 500:
                    raise ChannelConfirmError(f"Ошибка подтверждения: {last_error}")
            if attempt < self._max_attempts - 1:
                await self._sleep(0.5 * 2**attempt)
        raise ChannelConfirmError(f"Не удалось подтвердить канал: {last_error}")

    async def _post(self, envelope: PushChannelEnvelope) -> httpx.Response:
        """Выполняет POST без JWT, переиспользуя переданный клиент."""
        if self._client is not None:
            return await self._client.post(
                envelope.endpoint, json={"code": envelope.code}
            )
        async with httpx.AsyncClient(timeout=10.0) as client:
            return await client.post(envelope.endpoint, json={"code": envelope.code})

    async def _subscribe(self, topic: str) -> None:
        """Подписывается на топик уведомлений."""
        await self.push.subscribe_topic(topic)

    async def _unsubscribe(self, topic: str) -> None:
        """Отписывается от прежнего топика того же отправителя."""
        await self.push.unsubscribe_topic(topic)

    async def restore_subscriptions(self) -> None:
        """Переподписывает все активные каналы при каждом запуске приложения."""
        for channel in self.store.active_channels():
            try:
                await self._subscribe(channel.topic)
            except Exception:
                continue

    async def disconnect(self, topic: str) -> bool:
        """Отписывается, удаляет канал и его историю по явному действию пользователя."""
        channel = self.store.get_by_topic(topic)
        if channel is None:
            return False
        await self._unsubscribe(topic)
        self.store.remove(topic)
        self._notify_channels()
        return True

    async def handle_message(self, payload: dict) -> ChannelMessage | None:
        """Принимает push Dart-плагина: фильтрует, дедуплицирует и сохраняет."""
        if not isinstance(payload, dict):
            return None
        data = payload.get("data")
        if not isinstance(data, dict):
            return None
        if str(data.get("type", "")) == "channel_disabled":
            await self._handle_disabled(data)
            return None

        message = ChannelMessage.from_data(data, payload)
        if message is None:
            return None
        channel = self.store.get_by_topic(message.topic)
        if channel is None or channel.status != "active":
            return None
        if channel.sender != message.sender:
            return None
        if not self.store.add_message(message.topic, message.to_dict()):
            return None
        handler = self._handlers.get(message.type) or self._on_message
        if handler is not None:
            handler(message)
        return message

    async def _handle_disabled(self, data: dict) -> None:
        """Удаляет канал по data-only уведомлению channel_disabled."""
        topic = data.get("topic")
        sender = data.get("sender")
        channel = self.store.get_by_topic(str(topic or ""))
        if channel is None or channel.sender != str(sender or ""):
            return
        try:
            await self.push.unsubscribe_topic(channel.topic)
        except Exception:
            pass
        self.store.remove(channel.topic)
        self._notify_channels()
