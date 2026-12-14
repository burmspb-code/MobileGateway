"""Точка входа в приложение."""

import flet as ft

from src.core.api_client import ApiClient
from src.core.app_log import LOGGER
from src.core.channel_store import ChannelStore
from src.core.config import settings
from src.core.push import Push, PushErrorEvent, PushMessageEvent
from src.core.push_channel import link_from_route
from src.core.push_channels import ChannelService
from src.core.settings_store import SettingsStore
from src.core.storage_paths import (
    ensure_base_dirs,
    is_fresh_install,
    root_choice,
    selected_directory,
    using_system_directory,
)
from src.ui.app_shell import AppShell

PUSH_SERVICE: Push | None = None
"""Ссылка на сервис, чтобы Flet не удалил его сборщиком мусора."""

CHANNEL_SERVICE: ChannelService | None = None
"""Ссылка на сервис push-каналов на время работы приложения."""


async def main(page: ft.Page):
    """Точка входа: настраивает страницу и собирает каркас приложения."""
    ensure_base_dirs()
    LOGGER.debug(
        "app_installed" if is_fresh_install() else "app_launched",
        directory=str(selected_directory()),
        root=root_choice(),
        system=using_system_directory(),
    )
    page.title = settings.app_title
    page.theme_mode = ft.ThemeMode.SYSTEM
    page.bgcolor = ft.Colors.SURFACE_CONTAINER_LOW

    shell: AppShell | None = None
    pending: list[tuple[str, object]] = []
    handled_links: set[str] = set()

    def apply_event(kind: str, payload: object) -> None:
        """Применяет событие push к UI или откладывает до его создания."""
        if shell is None:
            pending.append((kind, payload))
            return
        if kind == "message":
            shell.show_push_message(payload if isinstance(payload, dict) else {})
        elif kind == "error":
            shell.show_push_error(str(payload))
        elif kind == "channels":
            shell.set_push_channels(list(payload or []))
        elif kind == "channel-message":
            shell.show_channel_message(payload if isinstance(payload, dict) else {})
        elif kind == "route":
            page.run_task(shell.handle_channel_link, str(payload))

    def handle_message(e: PushMessageEvent) -> None:
        """Передаёт входящий push в сервис каналов или показывает напрямую."""
        payload = {
            "message_id": e.message_id,
            "title": e.title,
            "body": e.body,
            "data": e.data or {},
        }
        if e.data and e.data.get("topic") and CHANNEL_SERVICE is not None:
            page.run_task(CHANNEL_SERVICE.handle_message, payload)
        else:
            apply_event("message", payload)

    def handle_error(e: PushErrorEvent) -> None:
        """Выводит ошибку push-сервиса в карточку уведомлений."""
        apply_event("error", e.message or "неизвестная ошибка")

    def handle_channels(channels) -> None:
        """Обновляет кнопки и индикатор каналов в карточке уведомлений."""
        apply_event("channels", channels)

    def handle_channel_message(message) -> None:
        """Показывает новое сообщение каналов в карточке уведомлений."""
        apply_event("channel-message", message.to_dict())

    def handle_route(e) -> None:
        """Перехватывает ссылку подключения, открытую в приложении."""
        link = link_from_route(e.route)
        if link is None or link in handled_links:
            return
        handled_links.add(link)
        apply_event("route", link)

    # Сервис должен зарегистрироваться до запуска сетевых задач AppShell,
    # иначе при сохранённом подключении он не попадает в Dart-клиент.
    global PUSH_SERVICE, CHANNEL_SERVICE
    PUSH_SERVICE = Push(on_message=handle_message, on_error=handle_error)

    channel_store = ChannelStore()
    channel_service = ChannelService(
        PUSH_SERVICE,
        channel_store,
        on_channels=handle_channels,
        on_message=handle_channel_message,
    )
    CHANNEL_SERVICE = channel_service

    store = SettingsStore(page)
    api_client = ApiClient()
    shell = AppShell(
        page,
        app_title=settings.app_title,
        settings_store=store,
        api_client=api_client,
        channel_service=channel_service,
    )
    page.add(shell)
    page.on_route_change = handle_route

    for kind, payload in pending:
        apply_event(kind, payload)
    pending.clear()
    shell.set_push_channels(channel_store.channels())
    page.run_task(channel_service.restore_subscriptions)

    initial_link = link_from_route(page.route)
    if initial_link is not None:
        handled_links.add(initial_link)
        page.run_task(shell.handle_channel_link, initial_link)


if __name__ == "__main__":
    ft.run(main)
