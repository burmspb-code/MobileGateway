"""Создаёт скриншоты приложения 1080x1920 для карточки RuStore.

Запуск: `flet run scripts/make_screenshots.py`.
Пользовательские данные и RuStore не нужны — используется демо- cards.
"""

import asyncio
import io
import sys
from pathlib import Path

import flet as ft
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.core.api_client import ApiClient  # noqa: E402
from src.core.settings_store import SettingsStore  # noqa: E402
from src.ui.app_shell import AppShell  # noqa: E402

OUTPUT = ROOT / "screenshots"


async def capture(page: ft.Page, shell: AppShell, name: str) -> None:
    """Делает снимок страницы и сохраняет его в папку screenshots."""
    await asyncio.sleep(0.4)
    data = await page.take_screenshot(pixel_ratio=2, delay=300)
    image = Image.open(io.BytesIO(data)).convert("RGB")
    image = image.resize((1080, 1920), Image.Resampling.LANCZOS)
    image.save(OUTPUT / name, "PNG")
    print(f"Скриншот: {OUTPUT / name} ({image.width}x{image.height})")


def show_demo_channels(shell: AppShell) -> None:
    """Показывает два демо-канала: раскрытую историю и непрочитанное уведомление."""
    notifications = shell.home_view.notifications_view
    notifications.set_channels(
        [
            {"topic": "camera", "sender": "Камера", "providerId": "demo", "status": "active"},
            {
                "topic": "daily_journal",
                "sender": "Дневной отчёт",
                "providerId": "demo",
                "status": "active",
            },
        ]
    )
    notifications.show_channel_history(
        "camera",
        "Камера",
        [
            {"title": "Обнаружено движение", "body": "Движение в зоне наблюдения"},
            {"title": "Статус камеры", "body": "Профиль armed, камера онлайн"},
        ],
    )
    notifications._read_topics.add("camera")
    notifications._topics_with_messages.add("daily_journal")
    notifications.set_channels(notifications.channels)


def show_demo_connection(shell: AppShell) -> None:
    """Показывает подключённое состояние с активными действиями главного экрана."""
    details = "Адрес: https://demo.mib.local\nТокен получен, можно работать."
    shell.home_view.set_connection_summary(
        "Подключено", details, is_configured=True, has_connection=True
    )
    shell.settings_view.update_connection_state(True)


DEMO_MODULES = {
    "total": 2,
    "enabled": 2,
    "modules": [
        {
            "name": "health",
            "title": "Здоровье сервиса",
            "client_description": "Диагностика и отчёт безопасности сервера",
            "instructions": "Проверки здоровья и безопасность системы",
        },
        {
            "name": "camera",
            "title": "Камера",
            "client_description": "События, снимки и видео с камеры",
            "instructions": "Статус камеры, события и live-поток",
        },
    ],
}
"""Демо-каталог модулей для скриншотов без обращения к серверу."""


async def main(page: ft.Page) -> None:
    """Собирает состояния приложения и сохраняет снимки."""  # noqa: D401
    OUTPUT.mkdir(parents=True, exist_ok=True)
    page.enable_screenshots = True
    page.window.width = 540
    page.window.height = 960
    page.window.resizable = False
    await page.window.center()
    page.title = "Mobile Gateway"
    page.theme_mode = ft.ThemeMode.SYSTEM
    page.bgcolor = ft.Colors.SURFACE_CONTAINER_LOW

    shell = AppShell(
        page,
        settings_store=SettingsStore(page),
        api_client=ApiClient(),
    )
    page.add(shell)
    page.update()

    await capture(page, shell, "01_home.png")

    show_demo_channels(shell)
    show_demo_connection(shell)
    shell.home_view.set_capabilities([], {"total": 0, "enabled": 0, "modules": []})
    await capture(page, shell, "02_messages.png")

    shell.home_view.notifications_view.set_channels([])
    shell.home_view.set_capabilities([], DEMO_MODULES)
    await capture(page, shell, "03_modules.png")

    notifications = shell.home_view.notifications_view
    notifications._read_topics.clear()
    notifications._topics_with_messages.clear()
    notifications.set_channels(
        [
            {"topic": "camera", "sender": "Камера", "providerId": "demo", "status": "active"},
            {
                "topic": "daily_journal",
                "sender": "Дневной отчёт",
                "providerId": "demo",
                "status": "active",
            },
        ]
    )
    notifications._topics_with_messages.add("daily_journal")
    notifications.set_channels(notifications.channels)
    await capture(page, shell, "04_main.png")

    await page.window.close()


if __name__ == "__main__":
    ft.run(main)
