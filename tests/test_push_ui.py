"""Тесты сервиса push-уведомлений RuStore и карточки уведомлений."""

import flet as ft
from flet.controls.control_event import get_event_field_type
from flet.utils import from_dict

from src.core.push import Push, PushErrorEvent, PushMessageEvent
from src.ui.views.notifications_view import NotificationsView


def test_event_annotations_are_resolvable():
    """Flet разбирает типы событий сервиса без ошибки tuple index out of range."""
    service = Push()
    expected = {
        "on_message": PushMessageEvent,
        "on_error": PushErrorEvent,
    }
    for field, event_type in expected.items():
        assert get_event_field_type(service, field) is event_type


def test_error_event_keeps_message():
    """Flet переносит текст ошибки в поле события."""
    error = from_dict(PushErrorEvent, {"name": "error", "control": None, "message": "сбой"})
    assert error.message == "сбой"


def test_message_event_keeps_push_data():
    """Flet переносит data из Dart в событие сообщения."""
    message = from_dict(
        PushMessageEvent,
        {
            "name": "message",
            "control": None,
            "message_id": "m1",
            "title": "Напоминание",
            "body": "Пора",
            "data": {"topic": "dj_1", "sender": "Daily Journal"},
        },
    )
    assert message.data == {"topic": "dj_1", "sender": "Daily Journal"}


def test_view_has_no_debug_diagnostics():
    """В карточке нет журнала диагностики, токена и копирования логов."""
    view = NotificationsView()
    assert not hasattr(view, "statuses")
    assert not hasattr(view, "token_text")
    assert not hasattr(view, "copy_diagnostics_button")


def test_error_is_shown_in_card():
    """Ошибка подключения показывается пользователю, а не в скрытом журнале."""
    view = NotificationsView()
    view.set_error("Некорректная ссылка")
    assert "Некорректная ссылка" in view.error_text.value


def test_subscribe_menu_shows_two_options():
    """Кнопка «Подписаться» раскрывает «По QR-коду» и «По ссылке»."""
    connected: list[bool] = []
    view = NotificationsView(on_connect=lambda: connected.append(True))
    assert not view.qr_button.visible
    assert not view.link_mode_button.visible

    view.subscribe_button.on_click(None)
    assert view.qr_button.visible
    assert view.link_mode_button.visible

    view.qr_button.on_click(None)
    assert connected == [True]
    assert not view.qr_button.visible
    assert not view.link_actions.visible


def test_link_mode_opens_field_and_uses_callback():
    """«По ссылке» показывает поле, а кнопка передаёт ссылку в обработчик."""
    links: list[str] = []
    view = NotificationsView(on_connect_link=links.append)
    view.subscribe_button.on_click(None)
    view.link_mode_button.on_click(None)
    assert view.link_field.visible
    assert view.link_button.visible
    assert view.link_cancel_button.visible
    assert view.link_button.content == "Подключиться"
    assert view.link_cancel_button.content == "Отмена"
    view.link_field.value = "https://example.test/link/?d=abc"
    view.link_button.on_click(None)
    assert links == ["https://example.test/link/?d=abc"]


def test_cancel_link_returns_to_initial_view():
    """«Отмена» закрывает ввод ссылки и очищает поле и ошибку."""
    view = NotificationsView()
    view.subscribe_button.on_click(None)
    view.link_mode_button.on_click(None)
    view.link_field.value = "https://example.test/?d=abc"
    view.set_error("Некорректная ссылка")

    view.link_cancel_button.on_click(None)
    assert not view.link_actions.visible
    assert not view.link_field.visible
    assert not view.link_cancel_button.visible
    assert view.link_field.value == ""
    assert view.error_text.value == ""
    assert not view.subscribe_actions.visible


def test_channel_indicator_and_app_buttons():
    """Индикатор показывает активный канал, кнопки приложений созданы по sender."""
    view = NotificationsView()
    view.set_channels([{"sender": "Daily Journal", "topic": "dj_1", "status": "active"}])
    assert view.channel_dot.bgcolor == ft.Colors.GREEN_500
    assert len(view.channels_list.controls) == 1
    assert view.channels_list.controls[0].content == "Daily Journal"

    view.set_channels([{"sender": "Daily Journal", "topic": "dj_1", "status": "off"}])
    assert view.channel_dot.bgcolor == ft.Colors.RED_500

    view.set_channels([])
    assert view.channel_dot.bgcolor == ft.Colors.GREY_400
    assert "Подписаться" in view.channels_list.controls[0].value


def test_multiple_sources_are_shown_on_panel():
    """Панель показывает каждый подключённый источник отдельной кнопкой."""
    view = NotificationsView()
    view.set_channels(
        [
            {
                "sender": "Daily Journal",
                "providerId": "daily_journal",
                "topic": "dj_1",
                "status": "active",
            },
            {
                "sender": "mib-api-server",
                "providerId": "api_server",
                "topic": "api_1",
                "status": "active",
            },
        ]
    )
    assert [control.content for control in view.channels_list.controls] == [
        "Daily Journal · daily_journal",
        "mib-api-server · api_server",
    ]


def test_channel_history_and_unsubscribe():
    """Кнопка приложения раскрывает историю и «Отписаться», повтор сворачивает."""
    selected: list[str] = []
    removed: list[str] = []
    view = NotificationsView(
        on_select_channel=selected.append,
        on_disconnect=removed.append,
    )
    channel = {"sender": "Daily Journal", "topic": "dj_1", "status": "active"}
    view.set_channels([channel])
    view.channels_list.controls[0].on_click(None)
    assert selected == ["dj_1"]

    view.show_channel_history(
        "dj_1", "Daily Journal", [{"title": "Старое", "body": "текст"}]
    )
    view.add_channel_message({"topic": "dj_1", "type": "reminder", "body": "новое"})
    assert len(view.messages_list.controls) == 3
    assert view.unsubscribe_button.visible

    view.unsubscribe_button.on_click(None)
    assert removed == ["dj_1"]

    view.channels_list.controls[0].on_click(None)
    assert not view.unsubscribe_button.visible
    assert view.messages_list.controls == [view.empty_text]


def test_messages_are_prepended_and_limited():
    """Новые сообщения идут первыми, список ограничен десятью записями."""
    view = NotificationsView()
    view.add_message({"title": "Тест", "body": "Привет"})
    assert len(view.messages_list.controls) == 1
    row = view.messages_list.controls[0]
    assert "Тест" in row.content.controls[0].value

    for index in range(12):
        view.add_message({"data": {"number": index}})
    assert len(view.messages_list.controls) == 10
