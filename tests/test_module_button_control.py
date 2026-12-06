"""Тесты контроля кнопок обновления модулей на обоих экранах."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

from src.core.api_client import ApiClient, HealthCheck, _format_health_check_result
from src.core.config import ConnectionSettings
from src.ui.app_shell import AppShell
from src.ui.views.home_view import HomeView
from src.ui.views.settings_view import SettingsView


def _make_home(**callbacks):
    """Создаёт главный экран с безопасными заглушками колбэков."""
    return HomeView(
        on_open_settings=callbacks.get("on_open_settings", lambda: None),
        on_check_health=callbacks.get("on_check_health", lambda: None),
        on_refresh_capabilities=callbacks.get("on_refresh_capabilities", lambda: None),
    )


def _make_shell(settings: ConnectionSettings):
    """Создаёт каркас приложения с заданными настройками подключения."""
    store = MagicMock()
    store.load.return_value = settings
    return AppShell(page=MagicMock(), settings_store=store, api_client=ApiClient())


def test_settings_button_state_follows_connection():
    """Кнопка в настройках заблокирована без адреса или токена."""
    empty = SettingsView(initial=ConnectionSettings())
    assert empty.refresh_modules_button.disabled
    assert not empty.modules_card.visible

    no_token = SettingsView(initial=ConnectionSettings(api_url="https://example.com"))
    assert no_token.refresh_modules_button.disabled

    connected = SettingsView(
        initial=ConnectionSettings(api_url="https://example.com", api_token="token")
    )
    assert not connected.refresh_modules_button.disabled
    assert connected.modules_card.visible

    connected.update_connection_state(False)
    assert connected.refresh_modules_button.disabled
    assert not connected.modules_card.visible

    connected.update_connection_state(True)
    assert not connected.refresh_modules_button.disabled
    assert connected.modules_card.visible


def test_home_button_state_follows_connection():
    """Главная кнопка «Обновить модули» учитывает реальное подключение."""
    home = _make_home()

    home.set_connection_summary("Не настроено", "Нет адреса", False)
    assert home.refresh_button.disabled
    assert not home._has_connection

    home.set_connection_summary("Не авторизован", "Нет токена", True, has_connection=False)
    assert home.refresh_button.disabled

    home.set_connection_summary("Подключено", "Есть токен", True, has_connection=True)
    assert not home.refresh_button.disabled
    assert home._has_connection


def test_home_refresh_restores_button_state():
    """После обновления кнопка возвращается в состояние по подключению."""
    home = _make_home()
    home.set_connection_summary("Не авторизован", "Нет токена", True, has_connection=False)
    asyncio.run(home._on_refresh_capabilities(None))
    assert home.refresh_button.disabled

    calls = []

    async def refresh():
        """Имитирует успешную загрузку возможностей."""
        calls.append(1)

    home = _make_home(on_refresh_capabilities=refresh)
    home.set_connection_summary("Подключено", "Есть токен", True, has_connection=True)
    asyncio.run(home._on_refresh_capabilities(None))
    assert calls == [1]
    assert not home.refresh_button.disabled
    assert not home.loading_text.visible

    async def fail():
        """Имитирует ошибку загрузки возможностей."""
        raise RuntimeError("сервер недоступен")

    home = _make_home(on_refresh_capabilities=fail)
    home.set_connection_summary("Подключено", "Есть токен", True, has_connection=True)
    asyncio.run(home._on_refresh_capabilities(None))
    assert not home.refresh_button.disabled


def test_app_shell_syncs_both_buttons():
    """Каркас синхронизирует состояние обеих кнопок при запуске."""
    connected = _make_shell(
        ConnectionSettings(api_url="https://example.com", api_token="token")
    )
    assert not connected.home_view.refresh_button.disabled
    assert not connected.settings_view.refresh_modules_button.disabled
    assert connected.settings_view.modules_card.visible

    disconnected = _make_shell(ConnectionSettings(api_url="https://example.com"))
    assert disconnected.home_view.refresh_button.disabled
    assert disconnected.settings_view.refresh_modules_button.disabled
    assert not disconnected.settings_view.modules_card.visible


def test_health_check_result_is_formatted_and_returned():
    """Адаптер health-проверки понимает dataclass и возвращает результат для UI."""
    check = HealthCheck(
        name="nginx", ok=True, status="degraded", detail="медленно", duration_ms=12.0
    )
    assert "degraded" in _format_health_check_result("nginx", check)
    assert "успешно" in _format_health_check_result(
        "nginx", {"status": "ok", "detail": ""}
    )

    shell = AppShell(page=MagicMock(), api_client=MagicMock())
    shell.api_client.run_health_check = AsyncMock(return_value=check)
    result = asyncio.run(shell._on_health_check_specific("nginx"))
    assert result.ok
    assert "degraded" in result.message
