"""Тесты рабочего окна камеры."""

import asyncio
import inspect
from unittest.mock import AsyncMock

import flet as ft

from src.ui.views.camera_view import CameraView


def _view(status: dict, events: list, control_result: dict):
    """Создаёт окно камеры с предсказуемыми ответами API."""
    return CameraView(
        on_status=AsyncMock(return_value=status),
        on_events=AsyncMock(return_value=events),
        on_control=AsyncMock(return_value=control_result),
    )


def test_camera_view_shows_status_events_and_control_result():
    """Окно показывает статус, события и результат управления профилем."""
    view = _view(
        {
            "profile": "armed",
            "camera_online": True,
            "camera_fps": 12.5,
            "connection_quality": "good",
            "detection_enabled": True,
            "reconnects_last_hour": 1,
            "review_queue_bytes": 0,
            "server_time": "2026-12-06T12:00:00+03:00",
        },
        [
            {
                "id": "event-1",
                "time": 1796025539.0,
                "label": "person",
                "score": 0.75,
                "has_snapshot": True,
                "has_clip": True,
            }
        ],
        {"profile": "armed", "ok": True, "changed_at": "2026-12-06T12:00:00+03:00"},
    )

    asyncio.run(view._show_status())
    assert "Профиль: armed" in view.result_text.value
    assert "онлайн" in view.result_text.value
    assert "FPS: 12.5" in view.result_text.value

    asyncio.run(view._show_events())
    assert "Событий загружено: 1" in view.result_text.value
    assert len(view.events_list.controls) == 1
    assert "person" in view.events_list.controls[0].content.controls[0].value

    asyncio.run(view._set_profile("armed"))
    assert "Профиль 'armed' установлен: успешно" in view.result_text.value
    view.on_control.assert_awaited_once_with("armed")


def test_camera_view_handles_empty_events_and_errors():
    """Пустой список и ошибка API выводятся без падения окна."""
    view = _view({}, [], {})
    asyncio.run(view._show_events())
    assert "Событий нет" in view.events_list.controls[0].value

    view.on_status = AsyncMock(side_effect=RuntimeError("нет сети"))
    asyncio.run(view._show_status())
    assert "Ошибка получения статуса" in view.result_text.value


def test_camera_click_handlers_are_awaitable():
    """Кнопки окна используют асинхронные обработчики для Flet."""
    view = _view({}, [], {})
    buttons = [
        control
        for control in view.controls
        if isinstance(control, ft.Row)
    ]
    handlers = [button.on_click for row in buttons for button in row.controls]
    assert len(handlers) == 4
    assert all(inspect.iscoroutinefunction(handler) for handler in handlers)
