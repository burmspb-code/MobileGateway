#!/usr/bin/env python3
"""Отладочный тест для проверки состояния кнопки."""

from src.core.config import ConnectionSettings
from src.ui.views.settings_view import SettingsView


def debug_button_state():
    """Проверяет состояние кнопки в разных сценариях."""
    
    print("=== Отладка состояния кнопки ===")
    
    # Сценарий 1: Без подключения
    print("\n1. Сценарий: Без подключения")
    settings_no = ConnectionSettings()
    view_no = SettingsView(initial=settings_no)
    
    print(f"  - initial.api_url: {settings_no.api_url}")
    print(f"  - initial.api_token: {settings_no.api_token}")
    print(f"  - Кнопка disabled: {view_no.refresh_modules_button.disabled}")
    print(f"  - hasattr refresh_modules_button: {hasattr(view_no, 'refresh_modules_button')}")
    
    # Сценарий 2: С подключением
    print("\n2. Сценарий: С подключением")
    settings_yes = ConnectionSettings(api_url="https://example.com", api_token="token")
    view_yes = SettingsView(initial=settings_yes)
    
    print(f"  - initial.api_url: {settings_yes.api_url}")
    print(f"  - initial.api_token: {settings_yes.api_token}")
    print(f"  - Кнопка disabled: {view_yes.refresh_modules_button.disabled}")
    print(f"  - hasattr refresh_modules_button: {hasattr(view_yes, 'refresh_modules_button')}")
    
    # Сценарий 3: Изменение состояния
    print("\n3. Сценарий: Изменение состояния")
    view_mixed = SettingsView(initial=settings_no)
    print(f"  - До update_connection_state(False): {view_mixed.refresh_modules_button.disabled}")
    
    view_mixed.update_connection_state(False)
    print(f"  - После update_connection_state(False): {view_mixed.refresh_modules_button.disabled}")
    
    view_mixed.update_connection_state(True)
    print(f"  - После update_connection_state(True): {view_mixed.refresh_modules_button.disabled}")
    
    print("\n=== Проверка метода _on_refresh_modules ===")
    
    # Сценарий 4: Нажатие на кнопку без подключения
    print("\n4. Сценарий: Нажатие на кнопку без подключения")
    view_click_no = SettingsView(initial=settings_no)
    print(f"  - До нажатия: {view_click_no.refresh_modules_button.disabled}")
    
    # Имитируем нажатие
    import asyncio
    asyncio.run(view_click_no._on_refresh_modules(None))
    print(f"  - После нажатия: {view_click_no.refresh_modules_button.disabled}")
    
    # Сценарий 5: Нажатие на кнопку с подключением
    print("\n5. Сценарий: Нажатие на кнопку с подключением")
    view_click_yes = SettingsView(initial=settings_yes)
    print(f"  - До нажатия: {view_click_yes.refresh_modules_button.disabled}")
    
    # Имитируем нажатие
    asyncio.run(view_click_yes._on_refresh_modules(None))
    print(f"  - После нажатия: {view_click_yes.refresh_modules_button.disabled}")


if __name__ == "__main__":
    debug_button_state()