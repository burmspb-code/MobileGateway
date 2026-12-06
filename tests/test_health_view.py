"""Тесты рабочего окна здоровья сервера."""

import asyncio
import inspect
from unittest.mock import AsyncMock

import flet as ft

from src.core.api_client import HealthCheckResult
from src.ui.views.health_view import HealthView


def _view(checks: list, report: dict):
    """Создаёт окно здоровья с предсказуемыми ответами API."""
    return HealthView(
        on_service=AsyncMock(
            return_value=HealthCheckResult(True, 200, "Соединение установлено (200)")
        ),
        on_checks=AsyncMock(return_value=checks),
        on_check=AsyncMock(
            return_value=HealthCheckResult(True, None, "Проверка nginx прошла успешно")
        ),
        on_security=AsyncMock(return_value=report),
    )


def test_health_view_shows_service_checks_and_security():
    """Окно показывает самопроверку, проверки и отчёт безопасности."""
    report = {
        "checked_at": "2026-12-06T09:35:03+00:00",
        "ok": True,
        "status": "degraded",
        "ports": {"public_count": 3},
        "firewall": {"active": True},
        "ssh": {"password_auth": False, "permit_root_login": False},
        "activity": {"failed_auth": 2},
        "findings": [{"severity": "warning", "message": "Правила ufw неизвестны"}],
    }
    view = _view(
        [{"name": "nginx", "type": "systemd"}],
        report,
    )

    asyncio.run(view._show_service())
    assert "Соединение установлено" in view.result_text.value

    asyncio.run(view._show_checks())
    assert "Проверок найдено: 1" in view.result_text.value
    assert len(view.checks_list.controls) == 1

    run_button = view.checks_list.controls[0].content.controls[1]
    asyncio.run(run_button.on_click(None))
    assert "nginx прошла успешно" in view.result_text.value
    view.on_check.assert_awaited_once_with("nginx")

    asyncio.run(view._show_security())
    assert "Статус: degraded" in view.result_text.value
    assert "Публичных портов: 3" in view.result_text.value


def test_health_view_handles_errors_and_empty_checks():
    """Ошибки и пустой список проверок выводятся без падения окна."""
    view = _view([], {})
    asyncio.run(view._show_checks())
    assert "Проверок нет" in view.checks_list.controls[0].value

    view.on_service = AsyncMock(side_effect=RuntimeError("нет сети"))
    asyncio.run(view._show_service())
    assert "Ошибка проверки сервиса" in view.result_text.value


def test_health_buttons_and_clear_state():
    """Кнопки одного стиля, «Очистить» активна только при наличии данных."""
    view = _view([], {})
    buttons_row = view.controls[2]
    buttons = buttons_row.controls
    assert [button.content for button in buttons] == [
        "Проверить сервис",
        "Список проверок",
        "Отчёт безопасности",
    ]
    assert all(isinstance(button, ft.FilledButton) for button in buttons)
    assert all(inspect.iscoroutinefunction(button.on_click) for button in buttons)

    card = view.controls[-1]
    assert card.bgcolor == ft.Colors.TEAL_200
    clear = card.content.content.controls[0].controls[1]
    assert clear.content == "Очистить"
    assert clear.tooltip == "Очистить вывод"
    assert clear.disabled
    assert clear.bgcolor == ft.Colors.GREY_400

    view._set_result("Данные есть")
    assert not clear.disabled
    assert clear.bgcolor == ft.Colors.RED_700

    view._hide_result()
    assert clear.disabled
    assert clear.bgcolor == ft.Colors.GREY_400
    assert view.result_text.value == "Выберите проверку сервера."
