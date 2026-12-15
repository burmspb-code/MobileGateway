"""Сервис открывания настроек разрешений приложения."""

import flet as ft


@ft.control("AppSettings")
class AppSettings(ft.Service):
    """Сервис, открывающий системные настройки приложения."""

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
