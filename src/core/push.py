"""Сервис push-уведомлений RuStore для Flet-приложения."""

from dataclasses import dataclass

import flet as ft


@dataclass(kw_only=True)
class PushMessageEvent(ft.Event):
    """Событие входящего push-уведомления."""

    message_id: str | None = None
    title: str | None = None
    body: str | None = None
    data: dict | None = None
    """Строковые поля data из RuStore: topic, sender, task_id и другие."""
    opened: bool = False
    """True, если сообщение открыто пользователем нажатием на уведомление."""


@dataclass(kw_only=True)
class PushErrorEvent(ft.Event):
    """Событие ошибки инициализации push-сервиса."""

    message: str = ""


@ft.control("Push")
class Push(ft.Service):
    """Сервис push-уведомлений: входящие сообщения и подписки на топики."""

    on_message: ft.EventHandler[PushMessageEvent] | None = None
    """Вызывается при получении сообщения, пока приложение активно."""

    on_error: ft.EventHandler[PushErrorEvent] | None = None
    """Вызывается при ошибке инициализации push-сервиса."""

    async def subscribe_topic(self, topic: str) -> None:
        """Подписывает приложение на тему уведомлений."""
        await self._invoke_method("subscribeTopic", {"topic": topic})

    async def unsubscribe_topic(self, topic: str) -> None:
        """Отписывает приложение от темы уведомлений."""
        await self._invoke_method("unsubscribeTopic", {"topic": topic})
