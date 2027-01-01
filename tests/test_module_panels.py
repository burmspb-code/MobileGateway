"""Тесты предварительных панелей модулей и таймаута по умолчанию."""

import asyncio
import inspect
import json
from unittest.mock import AsyncMock, MagicMock

import flet as ft

from src.core.api_client import Capability, ModuleInfo, ModuleStatus
from src.core.config import ConnectionSettings
from src.core.settings_store import SettingsStore
from src.ui.app_shell import AppShell
from src.ui.styles import (
    CHANNEL_ARROW_BG_HAS_MESSAGES,
    CHEVRON_COLLAPSED,
    CHEVRON_EXPANDED,
)
from src.ui.views.home_view import HomeView


def _home() -> HomeView:
    """Создаёт главный экран с безопасными колбэками."""
    return HomeView(on_open_settings=lambda: None, on_check_health=lambda: None)


def test_home_sections_collapse_by_title_and_chevron():
    """Три верхних раздела главного экрана раскрываются и сворачиваются."""
    home = _home()
    assert len(home.controls) == 3
    for card, title in zip(
        home.controls, ("Подключение к серверу", "Уведомления", "Модули")
    ):
        column = card.content.content
        title_row = column.controls[0].controls[0]
        title_button, chevron = title_row.controls
        body = column.controls[1]
        assert isinstance(title_button, ft.TextButton)
        assert title_button.content.value == title
        assert isinstance(chevron, ft.IconButton)
        assert chevron.style is None or chevron.style.bgcolor is None
        assert chevron.icon == CHEVRON_COLLAPSED
        assert title_row.spacing == 0
        assert body.visible is False

        title_button.on_click(None)
        assert body.visible is True
        assert chevron.icon == CHEVRON_EXPANDED

        chevron.on_click(None)
        assert body.visible is False
        assert chevron.icon == CHEVRON_COLLAPSED


def test_notification_badge_tracks_unread_messages():
    """Кружок раздела «Уведомления» жёлтый при непрочитанных и серый после чтения."""
    home = _home()
    badge = home.notification_dot
    assert badge.width == home.status_dot.width
    assert badge.height == home.status_dot.height
    assert badge.bgcolor == ft.Colors.GREY_400
    assert home.notification_badge.content is badge

    view = home.notifications_view
    view.set_channels([{"sender": "Daily Journal", "topic": "dj_1", "status": "active"}])
    view.add_channel_message({"topic": "dj_1", "title": "Новое", "body": "Текст"})
    assert badge.bgcolor == CHANNEL_ARROW_BG_HAS_MESSAGES

    view.show_channel_history("dj_1", "Daily Journal", [{"title": "Новое", "body": "Текст"}])
    assert badge.bgcolor == ft.Colors.GREY_400

    # При открытой истории новое уведомление не подсвечивает кружок
    view.add_channel_message({"topic": "dj_1", "title": "Ещё", "body": "Текст"})
    assert badge.bgcolor == ft.Colors.GREY_400


def test_default_timeout_is_20_seconds():
    """Новые настройки и пустое хранилище используют таймаут 20 секунд."""
    assert ConnectionSettings().timeout == 20.0

    page = MagicMock()
    page.client_storage = None
    assert SettingsStore(page).load().timeout == 20.0


def test_invalid_stored_timeout_falls_back_to_20(tmp_path):
    """Некорректное сохранённое значение заменяется на 20 секунд."""
    page = MagicMock()
    page.client_storage = None
    store = SettingsStore(page)
    store._fallback_path = tmp_path / "settings.json"
    store._fallback_path.write_text(
        json.dumps({"mg.timeout": "не число"}), encoding="utf-8"
    )

    assert store.load().timeout == 20.0


def test_module_panels_show_action_without_expansion():
    """Панели модулей не раскрываются и сразу показывают описание и действие."""
    check_health = AsyncMock()
    open_module = MagicMock()
    home = HomeView(
        on_open_settings=lambda: None,
        on_check_health=check_health,
        on_open_module=open_module,
    )
    home.set_supported_modules(["health", "camera"])
    home.set_installed_modules(["health", "camera"])
    home.set_capabilities(
        [],
        {
            "total": 2,
            "enabled": 0,
            "modules": [
                {
                    "name": "health",
                    "title": "Здоровье",
                    "description": "Проверки",
                    "instructions": "Документация health",
                },
                {
                    "name": "camera",
                    "title": "Камера",
                    "description": "Видео",
                    "instructions": "Документация camera",
                },
            ],
        },
    )

    assert len(home.module_panels.controls) == 2
    assert home.module_panels.controls[0].bgcolor == ft.Colors.TEAL_200

    panel = home.module_panels.controls[0].content.controls
    assert isinstance(panel[0], ft.Text)
    assert panel[0].value == "Здоровье сервера"
    assert panel[1].value == "Проверки"
    action_button = panel[2].controls[0]
    docs_section = panel[3]
    assert docs_section.bgcolor == ft.Colors.TEAL_50
    docs_text = docs_section.content.controls[1]

    assert not action_button.disabled
    assert action_button.content == "Диагностика"
    assert action_button.expand is True
    assert action_button.bgcolor is None
    assert not any(isinstance(control, ft.IconButton) for control in panel)
    assert not docs_section.visible
    assert docs_text.value == "Документация health"
    assert docs_text.selectable

    camera_panel = home.module_panels.controls[1].content.controls
    assert camera_panel[2].controls[0].content == "Работа с камерой"

    asyncio.run(action_button.on_click(None))
    asyncio.run(camera_panel[2].controls[0].on_click(None))
    assert open_module.call_args_list == [(("health",), {}), (("camera",), {})]
    check_health.assert_not_awaited()


def test_click_handlers_are_awaitable():
    """Flet должен видеть асинхронные обработчики, а не лямбды с корутиной."""
    home = _home()
    home.set_supported_modules(["health"])
    home.set_installed_modules(["health"])
    capability = Capability(
        key="health_status",
        path="",
        method="GET",
        title="Проверить здоровье",
        description="",
        panel_group=None,
        sort_order=0,
        is_panel=False,
    )
    home.set_capabilities(
        [capability], {"modules": [{"name": "health", "title": "Здоровье"}]}
    )
    panel = home.module_panels.controls[0].content.controls
    action = panel[2].controls[0]

    assert inspect.iscoroutinefunction(action.on_click)


def test_home_shows_only_module_panels_without_endpoint_buttons():
    """Главный экран не показывает отдельные кнопки для эндпоинтов."""
    home = _home()
    capability = Capability(
        key="health_status",
        path="/api/mib/health/checks",
        method="GET",
        title="Проверить здоровье",
        description="Проверить доступность сервиса",
        panel_group="health",
        sort_order=1,
        is_panel=True,
    )
    home.set_capabilities(
        [capability],
        {
            "total": 1,
            "enabled": 1,
            "modules": [{"name": "health", "title": "Здоровье", "client_description": "Проверки"}],
        },
    )

    assert not any(
        isinstance(control, (ft.Card, ft.FilledButton, ft.FilledTonalButton))
        for control in home.modules_container.controls
    )
    assert len(home.module_panels.controls) == 1
    assert home.module_panels.controls[0].content.controls[1].value == "Проверки"


def test_unknown_module_action_stays_disabled():
    """Модуль без локального окна показывает неактивную кнопку."""
    home = _home()
    home.set_supported_modules(["health", "camera"])
    home.set_capabilities([], {"modules": [{"name": "other", "title": "Другой"}]})

    action_button = home.module_panels.controls[0].content.controls[2].controls[0]
    assert action_button.disabled
    assert action_button.content == "Не поддерживается"
    assert action_button.bgcolor == ft.Colors.GREY_400


def test_inactive_module_panel_has_single_connect_button():
    """Неподключённый модуль серый и предлагает только «Подключить»."""
    connects = []
    home = HomeView(
        on_open_settings=lambda: None,
        on_check_health=lambda: None,
        on_connect_module=connects.append,
    )
    home.set_supported_modules(["camera"])
    home.set_capabilities([], {"modules": [{"name": "camera", "title": "Камера"}]})

    panel = home.module_panels.controls[0]
    controls = panel.content.controls
    assert panel.bgcolor == ft.Colors.GREY_300
    assert not controls[3].visible
    action_button = controls[2].controls[0]
    assert not action_button.disabled
    assert action_button.content == "Подключить"
    asyncio.run(action_button.on_click(None))
    assert connects == ["camera"]


def test_app_shell_passes_module_instructions_to_panels():
    """Каркас передаёт документацию и пользовательское описание модулей."""
    store = MagicMock()
    store.load.return_value = ConnectionSettings(
        api_url="https://example.test", api_token="token"
    )
    shell = AppShell(page=MagicMock(), settings_store=store, api_client=MagicMock())
    module = ModuleInfo(
        name="health",
        title="Здоровье",
        description="Проверки состояния сервера",
        client_description="Проверки и отчёт о безопасности",
        prefix="/api/mib/health",
        version="1.0.0",
        enabled=True,
        present=True,
        endpoints_count=2,
        panels_count=1,
        instructions="Инструкция по health",
    )
    shell.api_client.get_modules_info = AsyncMock(
        return_value=ModuleStatus(
            total=1,
            present=1,
            enabled=1,
            modules=[module],
            capabilities=[],
        )
    )
    asyncio.run(shell._refresh_capabilities())

    assert len(shell.home_view.module_panels.controls) == 1
    panel = shell.home_view.module_panels.controls[0].content.controls
    assert panel[1].value == "Проверки и отчёт о безопасности"
    assert panel[3].content.controls[1].value == "Инструкция по health"
    assert len(shell.home_view.modules_container.controls) >= 1
