"""Локальный просмотр карточки уведомлений с искусственными событиями.

Запуск: `flet run scripts/push_ui_demo.py`.
Подключение к API-server и RuStore не требуется.
"""

import sys
from pathlib import Path

import flet as ft

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.core.api_client import ApiClient  # noqa: E402
from src.core.settings_store import SettingsStore  # noqa: E402
from src.ui.app_shell import AppShell  # noqa: E402


async def main(page: ft.Page) -> None:
    """Показывает карточку уведомлений с тестовыми данными."""
    page.title = "Push UI demo"
    page.theme_mode = ft.ThemeMode.SYSTEM
    page.bgcolor = ft.Colors.SURFACE_CONTAINER_LOW

    shell = AppShell(
        page,
        settings_store=SettingsStore(page),
        api_client=ApiClient(),
    )
    page.add(shell)

    shell.show_push_message(
        {
            "title": "Тестовое уведомление",
            "body": "Искусственное сообщение для проверки UI на ПК.",
        }
    )


if __name__ == "__main__":
    ft.run(main)
