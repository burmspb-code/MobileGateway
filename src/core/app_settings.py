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

    async def exit_app(self) -> None:
        """Завершает приложение и закрывает его задачу Android."""
        await self._invoke_method("exit")
