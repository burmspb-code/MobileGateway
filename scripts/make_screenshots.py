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


async def main(page: ft.Page) -> None:
    """Собирает три состояния приложения и сохраняет снимки."""  # noqa: D401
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

    shell.show_push_message(
        {"title": "Камера", "body": "Обнаружено движение в зоне наблюдения"}
    )
    shell.show_push_message(
        {"title": "Здоровье сервера", "body": "Проверка безопасности завершена"}
    )
    await capture(page, shell, "02_messages.png")

    shell.home_view.set_capabilities(
        [],
        {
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
        },
    )
    await capture(page, shell, "03_modules.png")

    await page.window.close()


if __name__ == "__main__":
    ft.run(main)
