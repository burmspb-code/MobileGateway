"""Подтверждение каналов RuStore, подписка на топики и маршрутизация push."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from src.core.app_log import LOGGER
from src.core.channel_store import ChannelRecord, ChannelStore
from src.core.identity import IdentityError, IdentityRequestError
from src.core.push import Push
from src.core.push_channel import PushChannelEnvelope

ChannelsCallback = Callable[[list[ChannelRecord]], None]
MessageCallback = Callable[["ChannelMessage"], None]
ConfirmCallback = Callable[[PushChannelEnvelope], Awaitable[dict]]
"""Подтверждает тикет v4 и возвращает provider, push_topic и sender."""
"""Обработчик сообщения: используется и для конкретного `type`, и как fallback."""


class ChannelConfirmError(Exception):
    """Сервер не подтвердил заявку на канал."""

    def __init__(
        self, message: str, *, code: str = "", detail: str = ""
    ) -> None:
        """Сохраняет код и текст ошибки провайдера для UI."""
        super().__init__(message)
        self.code = code
        self.detail = detail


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
        required = ("topic", "task_id", "type")
        values: dict[str, str] = {}
        for key in required:
            value = data.get(key)
            if not isinstance(value, str) or not value.strip():
                return None
            values[key] = value.strip()
        raw_sender = data.get("sender")
        sender = raw_sender.strip() if isinstance(raw_sender, str) else ""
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
            sender=sender,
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
        confirm: ConfirmCallback | None = None,
    ):
        """Создаёт сервис с подтверждением, подписками и фильтрацией push."""
        self.push = push
        self.store = store
        self._on_channels = on_channels
        self._on_message = on_message
        self._handlers: dict[str, MessageCallback] = {}
        self._confirm = confirm

    def _notify_channels(self) -> None:
        """Сообщает UI, что список каналов изменился."""
        if self._on_channels is not None:
            self._on_channels(self.store.channels())

    def register_handler(self, message_type: str, handler: MessageCallback) -> None:
        """Регистрирует обработчик для класса события `type`."""
        self._handlers[message_type] = handler

    async def connect(self, envelope: PushChannelEnvelope) -> ChannelRecord:
        """Подтверждает тикет v4, подписывается и сохраняет новый канал."""
        if self._confirm is None:
            raise ChannelConfirmError("Подтверждение каналов не настроено")
        try:
            response = await self._confirm(envelope)
        except IdentityRequestError as error:
            raise ChannelConfirmError(
                error.detail or error.code, code=error.code, detail=error.detail
            ) from error
        except IdentityError as error:
            raise ChannelConfirmError(str(error)) from error

        sender = str(response.get("sender", "") or "").strip()
        topic = str(response.get("push_topic", "") or "").strip()
        provider = str(response.get("provider", "") or "").strip()
        if not topic or not sender:
            raise ChannelConfirmError("В подтверждении нет топика или имени отправителя")
        if provider and provider != envelope.provider:
            raise ChannelConfirmError("Подтверждение выдано другому провайдеру")

        old_topic = self.store.upsert(
            ChannelRecord(
                sender=sender,
                provider_id=envelope.provider,
                topic=topic,
            )
        )
        if old_topic and old_topic != topic:
            await self._unsubscribe(old_topic)
        await self._subscribe(topic)
        LOGGER.debug(
            "push_channel_connected",
            provider_id=envelope.provider,
            history_count=len(self.store.history(topic)),
        )
        self._notify_channels()
        return self.store.get_by_topic(topic) or ChannelRecord(
            sender, topic, provider_id=envelope.provider
        )

    async def _subscribe(self, topic: str) -> None:
        """Подписывается на топик уведомлений."""
        await self.push.subscribe_topic(topic)

    async def _unsubscribe(self, topic: str) -> None:
        """Отписывается от прежнего топика того же отправителя."""
        await self.push.unsubscribe_topic(topic)

    async def restore_subscriptions(self) -> None:
        """Переподписывает все активные каналы при каждом запуске приложения."""
        for channel in self.store.active_channels():
            if self.store.get_by_topic(channel.topic) is None:
                continue
            try:
                await self._subscribe(channel.topic)
            except Exception as error:
                LOGGER.debug(
                    "push_channel_restore_failed",
                    provider_id=channel.provider_id,
                    error=str(error),
                )
                continue
            LOGGER.debug(
                "push_channel_restored",
                provider_id=channel.provider_id,
                history_count=len(self.store.history(channel.topic)),
            )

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
        if message.sender and message.sender != channel.sender:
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
        provider = str(data.get("provider", "") or "")
        channel = self.store.get_by_topic(str(topic or ""))
        if channel is None or (provider and channel.provider_id != provider):
            return
        try:
            await self.push.unsubscribe_topic(channel.topic)
        except Exception:
            pass
        self.store.remove(channel.topic)
        self._notify_channels()
