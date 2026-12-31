"""Сервис системных действий Android: настройки разрешений, фон и выход."""

import flet as ft


@ft.control("AppSettings")
class AppSettings(ft.Service):
    """Сервис, выполняющий системные действия Android."""

    async def open_app_details(self) -> None:
        """Открывает экран разрешений приложения в настройках Android."""
        await self._invoke_method("openSettings")

    async def has_permission(self) -> bool | None:
        """Проверяет разрешение на запись в хранилище."""
        value = await self._invoke_method("hasPermission")
        return bool(value) if value is not None else None

    async def request_permission(self) -> bool | None:
        """Запрашивает разрешение на запись в хранилище через Android."""
        value = await self._invoke_method("requestPermission")
        return bool(value) if value is not None else None

    async def background_app(self) -> None:
        """Сворачивает приложение в фон, не завершая его работу."""
        await self._invoke_method("background")

    async def start_foreground(self) -> None:
        """Запускает foreground-сервис, удерживающий приложение в фоне."""
        await self._invoke_method("startForeground")

    async def stop_foreground(self) -> None:
        """Останавливает foreground-сервис фоновых уведомлений."""
        await self._invoke_method("stopForeground")

    async def has_notification_permission(self) -> bool | None:
        """Проверяет разрешение на показ уведомлений (Android 13+)."""
        value = await self._invoke_method("hasNotificationPermission")
        return bool(value) if value is not None else None

    async def request_notification_permission(self) -> bool | None:
        """Запрашивает разрешение на показ уведомлений на Android 13+."""
        value = await self._invoke_method("requestNotificationPermission")
        return bool(value) if value is not None else None

    async def request_notification_permission_once(self) -> bool | None:
        """Запрашивает разрешение на уведомления один раз при первом запуске."""
        value = await self._invoke_method("requestNotificationPermissionOnce")
        return bool(value) if value is not None else None

    async def open_notification_settings(self) -> None:
        """Открывает системные настройки уведомлений приложения."""
        await self._invoke_method("openNotificationSettings")

    async def set_notification_options(self, sound: bool, vibration: bool) -> None:
        """Сохраняет нативные настройки звука и вибрации уведомлений."""
        await self._invoke_method(
            "setNotificationOptions", {"sound": sound, "vibration": vibration}
        )

    async def notification_diagnostics(self) -> dict | None:
        """Возвращает важность каналов, режим DND и настройки звука/вибрации."""
        value = await self._invoke_method("getNotificationDiagnostics")
        return dict(value) if isinstance(value, dict) else None
