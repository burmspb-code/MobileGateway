"""Flet-сервис копирования текста в системный буфер обмена."""

import flet as ft


@ft.control("Clipboard")
class Clipboard(ft.Service):
    """Сервис, копирующий текст в буфер через нативный канал Android."""

    async def copy(self, text: str) -> None:
        """Копирует переданный текст в системный буфер обмена."""
        await self._invoke_method("copy", {"text": text})
