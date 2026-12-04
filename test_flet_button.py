#!/usr/bin/env python3
"""Тест для проверки поведения Flet кнопки в состоянии disabled."""

import flet
from src.core.config import ConnectionSettings
from src.ui.views.settings_view import SettingsView


def test_flet_button_behavior():
    """Проверяет, как Flet обрабатывает disabled состояние кнопки."""
    
    print("=== Тест поведения Flet кнопки ===")
    
    # Проверим доступные компоненты
    print(f"Доступные атрибуты flet: {[attr for attr in dir(flet) if 'Button' in attr]}")
    
    # Тест 1: Кнопка в SettingsView
    print("\n1. Тест: Кнопка в SettingsView")
    settings = ConnectionSettings()
    view = SettingsView(initial=settings)
    
    print(f"  - Initial disabled: {view.refresh_modules_button.disabled}")
    print(f"  - Тип кнопки: {type(view.refresh_modules_button)}")
    
    # Меняем состояние вручную
    view.refresh_modules_button.disabled = False
    print(f"  - After disabled=False: {view.refresh_modules_button.disabled}")
    
    # Меняем обратно
    view.refresh_modules_button.disabled = True
    print(f"  - After disabled=True: {view.refresh_modules_button.disabled}")
    
    print("\n=== Тест завершен ===")


if __name__ == "__main__":
    test_flet_button_behavior()