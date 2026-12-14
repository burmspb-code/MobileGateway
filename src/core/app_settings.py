"""Сервис открывания настроек разрешений приложения."""

import flet as ft


@ft.control("AppSettings")
class AppSettings(ft.Service):
    """Сервис, открывающий системные настройки приложения."""

    async def open_app_details(self) -> None:
        """Открывает экран разрешений приложения в настройках Android."""
        await self._invoke_method("openSettings")
