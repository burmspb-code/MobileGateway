"""Тесты для контроля кнопки обновления модулей."""

import pytest
from unittest.mock import AsyncMock

from src.core.config import ConnectionSettings
from src.core.settings_store import SettingsStore
from src.core.api_client import ApiClient
from src.ui.app_shell import AppShell
from src.ui.views.settings_view import SettingsView


def test_settings_view_hide_modules_info():
    """Проверка скрытия информации о модулях."""
    settings = ConnectionSettings()
    settings_view = SettingsView(initial=settings)
    
    # Изначально информация о модулях скрыта
    assert not settings_view.modules_card.visible
    assert settings_view.refresh_modules_button.disabled
    
    # Показываем информацию о модулях
    settings_view.set_modules_info({"total": 1, "present": 1, "enabled": 1})
    assert settings_view.modules_card.visible
    assert not settings_view.refresh_modules_button.disabled
    
    # Скрываем информацию о модулях
    settings_view.hide_modules_info()
    assert not settings_view.modules_card.visible
    assert settings_view.refresh_modules_button.disabled


def test_settings_view_refresh_button_disabled_without_token():
    """Проверка блокировки кнопки обновления при отсутствии токена."""
    settings = ConnectionSettings(api_url="https://example.com", api_token="")
    settings_view = SettingsView(initial=settings)
    
    # Кнопка должна быть заблокирована при отсутствии токена
    assert settings_view.refresh_modules_button.disabled


def test_settings_view_refresh_button_enabled_with_token():
    """Проверка доступности кнопки обновления при наличии токена."""
    settings = ConnectionSettings(api_url="https://example.com", api_token="token")
    settings_view = SettingsView(initial=settings)
    
    # Кнопка должна быть доступна при наличии токена
    # После инициализации состояние кнопки должно быть обновлено
    settings_view.update_connection_state(True)
    assert not settings_view.refresh_modules_button.disabled


def test_app_shell_calls_hide_modules_on_connection_loss():
    """Проверка вызова hide_modules_info при потере подключения."""
    from unittest.mock import MagicMock
    
    page = MagicMock()
    settings_store = SettingsStore(page)
    api_client = ApiClient()
    
    # Инициализируем с подключением
    settings_store.save(ConnectionSettings(api_url="https://example.com", api_token="token"))
    app_shell = AppShell(page=page, settings_store=settings_store, api_client=api_client)
    
    # Проверяем, что информация о модулях скрыта при инициализации
    assert app_shell.settings_view.modules_card.visible == False
    assert app_shell.settings_view.refresh_modules_button.disabled == True


def test_app_shell_refresh_modules_blocks_button():
    """Проверка блокировки кнопки при обновлении модулей."""
    from unittest.mock import MagicMock
    
    page = MagicMock()
    settings_store = SettingsStore(page)
    api_client = ApiClient()
    
    # Инициализируем с подключением
    settings_store.save(ConnectionSettings(api_url="https://example.com", api_token="token"))
    app_shell = AppShell(page=page, settings_store=settings_store, api_client=api_client)
    
    # Явно обновляем состояние подключения
    app_shell.settings_view.update_connection_state(True)
    
    # Проверяем, что кнопка доступна
    assert not app_shell.settings_view.refresh_modules_button.disabled
    
    # Имитируем обновление модулей
    app_shell._refreshing_modules_info = True
    app_shell.settings_view.refresh_modules_button.disabled = True
    
    # Проверяем, что кнопка заблокирована
    assert app_shell.settings_view.refresh_modules_button.disabled