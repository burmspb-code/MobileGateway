"""Точка входа в приложение."""

import asyncio

import flet as ft

from src.core.api_client import ApiClient
from src.core.app_log import LOGGER
from src.core.app_settings import AppSettings
from src.core.channel_store import ChannelStore
from src.core.clipboard import Clipboard
from src.core.codec_probe import CodecProbe
from src.core.config import settings
from src.core.device_keys import DeviceKeys
from src.core.identity import IdentityClient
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
from src.ui.styles import APP_BG

PUSH_SERVICE: Push | None = None
"""Ссылка на сервис, чтобы Flet не удалил его сборщиком мусора."""

CHANNEL_SERVICE: ChannelService | None = None
"""Ссылка на сервис push-каналов на время работы приложения."""


async def _prepare_storage(page: ft.Page, app_settings: AppSettings) -> None:
    """Проверяет разрешение до выбора директории и объясняет пользователю."""
    has_permission = await app_settings.has_permission()
    if has_permission is None or has_permission:
        return

    confirmed = asyncio.Event()
    dialog = ft.AlertDialog(
        title=ft.Text("Доступ к файлам"),
        content=ft.Text(
            "Приложение сохраняет фото, видео, логи и события модулей в папку "
            "MobileGateway. Разрешите доступ к файлам, чтобы папка появилась "
            "в корне накопителя и была видна в проводнике."
        ),
        actions=[
            ft.TextButton("Продолжить", on_click=lambda e: confirmed.set()),
        ],
    )
    page.show_dialog(dialog)
    await confirmed.wait()
    page.pop_dialog()

    granted = await app_settings.request_permission()
    LOGGER.debug("storage_permission_requested", granted=granted)


async def _prepare_notifications(page: ft.Page, app_settings: AppSettings) -> None:
    """Запрашивает разрешение на уведомления один раз при первом запуске."""
    granted = await app_settings.has_notification_permission()
    if granted is None or granted:
        return
    diagnostics = await app_settings.notification_diagnostics()
    if diagnostics and diagnostics.get("asked"):
        LOGGER.debug("notification_permission_already_asked")
        return

    confirmed = asyncio.Event()
    dialog = ft.AlertDialog(
        title=ft.Text("Уведомления"),
        content=ft.Text(
            "Разрешите уведомления, чтобы получать напоминания и всплывающие "
            "баннеры Daily Journal. Управление звуком, вибрацией и важностью "
            "уведомлений доступно в системных настройках приложения."
        ),
        actions=[
            ft.TextButton("Продолжить", on_click=lambda e: confirmed.set()),
        ],
    )
    page.show_dialog(dialog)
    await confirmed.wait()
    page.pop_dialog()

    result = await app_settings.request_notification_permission_once()
    LOGGER.debug("notification_permission_requested", granted=result)


async def main(page: ft.Page):
    """Точка входа: настраивает страницу и собирает каркас приложения."""
    app_settings = AppSettings()
    page.services.append(app_settings)
    page.update()
    await _prepare_storage(page, app_settings)
    await _prepare_notifications(page, app_settings)

    ensure_base_dirs()
    LOGGER.debug(
        "app_installed" if is_fresh_install() else "app_launched",
        directory=str(selected_directory()),
        root=root_choice(),
        system=using_system_directory(),
    )
    page.title = settings.app_title
    page.theme_mode = ft.ThemeMode.SYSTEM
    page.bgcolor = APP_BG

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
            "opened": e.opened,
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
    store = SettingsStore(page)
    api_client = ApiClient()
    device_keys = DeviceKeys()
    page.services.append(device_keys)
    clipboard = Clipboard()
    page.services.append(clipboard)
    codec_probe = CodecProbe()
    page.services.append(codec_probe)
    identity_client = IdentityClient(device_keys)

    channel_service = ChannelService(
        PUSH_SERVICE,
        channel_store,
        on_channels=handle_channels,
        on_message=handle_channel_message,
        confirm=identity_client.confirm_channel,
    )
    CHANNEL_SERVICE = channel_service
    shell = AppShell(
        page,
        app_title=settings.app_title,
        settings_store=store,
        api_client=api_client,
        channel_service=channel_service,
        app_settings=app_settings,
        identity_client=identity_client,
        clipboard=clipboard,
        codec_probe=codec_probe,
    )
    # Перехватываем аппаратную кнопку «Назад» Android на корневом view:
    # Flet вызовет on_confirm_pop вместо завершения приложения.
    root_view = page.views[0]
    root_view.can_pop = False
    root_view.on_confirm_pop = shell.handle_system_back
    page.add(shell)
    page.on_route_change = handle_route
    page.on_app_lifecycle_state_change = lambda e: shell.handle_lifecycle_state(e.state)

    async def register_device() -> None:
        """Регистрирует устройство при первом запуске, не блокируя UI."""
        LOGGER.log("device_registration_task_started")
        try:
            await identity_client.ensure_identity()
        except Exception as error:
            LOGGER.log(
                "device_registration_failed",
                level="ERROR",
                error=f"{type(error).__name__}: {error}",
            )

    page.run_task(register_device)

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
