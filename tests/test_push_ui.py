"""Тесты сервиса push-уведомлений RuStore и карточки уведомлений."""

import asyncio

import flet as ft
from flet.controls.control_event import get_event_field_type
from flet.utils import from_dict

from src.core.push import Push, PushErrorEvent, PushMessageEvent
from src.ui.styles import (
    CARD_BUTTON_STYLE,
    CHANNEL_ARROW_BG_HAS_MESSAGES,
    CHANNEL_ARROW_BG_IDLE,
    CHANNEL_ARROW_ICON,
    CHEVRON_COLLAPSED,
    CHEVRON_EXPANDED,
    MODULE_DOCS_BG,
    MODULE_PANEL_BG,
)
from src.ui.views.notifications_view import (
    FLASH_CYCLES,
    FLASH_STEP_SECONDS,
    NotificationsView,
)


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
    assert message.opened is False


def test_message_event_keeps_opened_flag():
    """Flet переносит флаг открытия уведомления пользователем."""
    message = from_dict(
        PushMessageEvent,
        {
            "name": "message",
            "control": None,
            "title": "Тревога",
            "body": "Событие",
            "data": {"topic": "dj_1"},
            "opened": True,
        },
    )
    assert message.opened is True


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
    assert view.error_text.value == "Ошибка подключения"
    assert view.error_text.visible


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


def test_subscribe_button_matches_card_buttons():
    """Кнопка «Подписаться» использует общий стиль кнопок карточек."""
    view = NotificationsView()
    assert view.subscribe_button.style is CARD_BUTTON_STYLE


def test_subscribed_channel_and_history_use_teal_background():
    """Активная подписка и раскрытая история выделены бирюзовым фоном."""
    view = NotificationsView()
    view.set_channels([{"sender": "Daily Journal", "topic": "dj_1", "status": "active"}])
    button = view.channels_list.controls[0]
    assert button.style.bgcolor == ft.Colors.TEAL_200
    assert button.style.color == ft.Colors.BLACK_87

    view.show_channel_history(
        "dj_1", "Daily Journal", [{"title": "Старое", "body": "текст"}]
    )
    assert view.history_panel.bgcolor == ft.Colors.TEAL_200

    view.channels_list.controls[0].on_click(None)
    assert view.history_panel.bgcolor is None


def test_arrow_background_marks_unread_and_read_messages():
    """Подложка жёлтая до закрытия списка и белая после прочтения."""
    view = NotificationsView()
    view.set_channels([{"sender": "Daily Journal", "topic": "dj_1", "status": "active"}])
    arrow = view.channels_list.controls[0].content.controls[0]

    assert arrow.bgcolor == CHANNEL_ARROW_BG_IDLE
    view.add_channel_message({"topic": "dj_1", "title": "Новое", "body": "текст"})
    arrow = view.channels_list.controls[0].content.controls[0]
    assert arrow.bgcolor == CHANNEL_ARROW_BG_HAS_MESSAGES
    assert not view.history_panel.visible

    view.show_channel_history(
        "dj_1", "Daily Journal", [{"title": "Новое", "body": "текст"}]
    )
    arrow = view.channels_list.controls[0].content.controls[0]
    assert arrow.bgcolor == CHANNEL_ARROW_BG_IDLE  # индикатор гаснет при открытии
    assert view.history_panel.visible

    # Новое уведомление при открытом списке некрасит стрелку в жёлтый
    view.add_channel_message({"topic": "dj_1", "title": "Ещё", "body": "текст"})
    arrow = view.channels_list.controls[0].content.controls[0]
    assert arrow.bgcolor == CHANNEL_ARROW_BG_IDLE

    view.channels_list.controls[0].on_click(None)
    arrow = view.channels_list.controls[0].content.controls[0]
    assert arrow.bgcolor == CHANNEL_ARROW_BG_IDLE
    assert not view.history_panel.visible


def test_two_apps_have_independent_arrow_states():
    """Каждое приложение хранит своё состояние сообщений и историю."""
    view = NotificationsView()
    view.set_channels(
        [
            {"sender": "Daily Journal", "topic": "dj_1", "status": "active"},
            {"sender": "API server", "topic": "api_1", "status": "active"},
        ]
    )
    view.add_channel_message({"topic": "api_1", "title": "Новое", "body": "текст"})

    arrows = [button.content.controls[0] for button in view.channels_list.controls]
    assert arrows[0].bgcolor == CHANNEL_ARROW_BG_IDLE
    assert arrows[1].bgcolor == CHANNEL_ARROW_BG_HAS_MESSAGES

    view.show_channel_history("api_1", "API server", [])
    assert [control.value for control in view.messages_list.controls] == [
        "Уведомления: API server"
    ]
    arrows = [button.content.controls[0] for button in view.channels_list.controls]
    assert arrows[0].bgcolor == CHANNEL_ARROW_BG_IDLE
    assert arrows[1].bgcolor == CHANNEL_ARROW_BG_IDLE

    view.channels_list.controls[-1].on_click(None)
    arrows = [button.content.controls[0] for button in view.channels_list.controls]
    assert arrows[0].bgcolor == CHANNEL_ARROW_BG_IDLE
    assert arrows[1].bgcolor == CHANNEL_ARROW_BG_IDLE


def test_selected_channel_and_history_form_single_surface():
    """Выбранное приложение и история имеют сплошной фон без двойного скругления."""
    view = NotificationsView()
    view.set_channels(
        [
            {"sender": "API server", "topic": "api_1", "status": "active"},
            {"sender": "Daily Journal", "topic": "dj_1", "status": "active"},
        ]
    )
    view.show_channel_history(
        "api_1", "API server", [{"title": "Старое", "body": "текст"}]
    )

    buttons = view.channels_list.controls
    assert buttons[-1].content.controls[1].value == "API server"
    radius = buttons[-1].style.shape.radius
    assert (radius.top_left, radius.top_right) == (8, 8)
    assert (radius.bottom_left, radius.bottom_right) == (0, 0)

    panel_radius = view.history_panel.border_radius
    assert (panel_radius.top_left, panel_radius.top_right) == (0, 0)
    assert (panel_radius.bottom_left, panel_radius.bottom_right) == (0, 0)
    unsub_radius = view.unsubscribe_container.border_radius
    assert (unsub_radius.top_left, unsub_radius.top_right) == (0, 0)
    assert (unsub_radius.bottom_left, unsub_radius.bottom_right) == (8, 8)
    assert view.unsubscribe_container.bgcolor == MODULE_PANEL_BG
    assert view.channel_history.spacing == 0
    assert view.channel_history.horizontal_alignment == ft.CrossAxisAlignment.STRETCH
    assert view.channels_list.horizontal_alignment == ft.CrossAxisAlignment.STRETCH
    assert view.history_panel.margin.top == -4
    assert buttons[-1].content.controls[0].content.icon == CHEVRON_EXPANDED

    buttons[-1].on_click(None)
    assert all(
        button.style.shape.radius == 8 for button in view.channels_list.controls
    )
    assert all(
        button.content.controls[0].content.icon == CHEVRON_COLLAPSED
        for button in view.channels_list.controls
    )
    assert view.history_panel.border_radius == 8
    assert view.history_panel.margin == 0
    assert not view.unsubscribe_container.visible


def test_no_empty_history_placeholder():
    """Заглушка «Сообщений пока нет» не выводится в панели уведомлений."""
    view = NotificationsView()
    view.set_channels([{"sender": "Daily Journal", "topic": "dj_1", "status": "active"}])
    view.show_channel_history("dj_1", "Daily Journal", [])
    assert [control.value for control in view.messages_list.controls] == [
        "Уведомления: Daily Journal"
    ]
    assert not hasattr(view, "empty_text")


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
    assert not view.error_text.visible
    assert not view.subscribe_actions.visible


def test_channel_button_has_no_status_dot():
    """Кнопка приложения содержит только стрелку и имя, без кружка статуса."""
    view = NotificationsView()
    view.set_channels([{"sender": "Daily Journal", "topic": "dj_1", "status": "active"}])
    assert len(view.channels_list.controls) == 1
    parts = view.channels_list.controls[0].content.controls
    assert len(parts) == 2
    assert parts[0].content.icon == CHEVRON_COLLAPSED
    assert parts[0].content.color == CHANNEL_ARROW_ICON
    assert parts[1].value == "Daily Journal"

    view.set_channels([{"sender": "Daily Journal", "topic": "dj_1", "status": "off"}])
    parts = view.channels_list.controls[0].content.controls
    assert len(parts) == 2

    view.set_channels([])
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
    assert [
        control.content.controls[1].value for control in view.channels_list.controls
    ] == [
        "Daily Journal",
        "mib-api-server",
    ]
    assert "daily_journal" in view.channels_list.controls[0].tooltip
    assert "api_server" in view.channels_list.controls[1].tooltip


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
    assert view.messages_list.controls == []
    assert not view.history_panel.visible


def test_messages_are_prepended_and_limited():
    """Новые сообщения идут первыми, список ограничен десятью записями."""
    view = NotificationsView()
    view.add_message({"title": "Тест", "body": "Привет"})
    assert len(view.messages_list.controls) == 1
    row = view.messages_list.controls[0]
    assert "Тест" in row.content.content.content.controls[0].controls[0].value

    for index in range(12):
        view.add_message({"data": {"number": index}})
    assert len(view.messages_list.controls) == 10


def test_interactive_rows_tap_swipe_and_selection():
    """Тап открывает сообщение, свайп и выбор удаляют его через колбэки."""
    opened: list[dict] = []
    deleted: list[list[str]] = []
    cleared: list[str] = []
    view = NotificationsView(
        on_open_message=opened.append,
        on_delete_messages=deleted.append,
        on_clear_topic=cleared.append,
    )
    view.set_channels([{"sender": "Daily Journal", "topic": "dj_1", "status": "active"}])
    view.show_channel_history(
        "dj_1",
        "Daily Journal",
        [
            {"id": "m1", "topic": "dj_1", "title": "Первое", "body": "Текст 1"},
            {"id": "m2", "topic": "dj_1", "title": "Второе", "body": "Текст 2"},
        ],
    )
    first = view.messages_list.controls[1]
    assert first.dismiss_direction == ft.DismissDirection.END_TO_START

    first.content.on_tap(None)
    assert opened[0]["id"] == "m1"

    first.content.on_long_press(None)
    assert view._selection_mode is True
    assert view.selection_bar.visible is True
    assert view.selection_bar.horizontal_alignment == ft.CrossAxisAlignment.CENTER
    assert view.delete_selected_button.expand is True
    assert view.delete_all_button.expand is True
    assert view.delete_selected_button.style.shape.radius == 10
    assert isinstance(view.cancel_selection_button, ft.FilledButton)
    assert view.cancel_selection_button.expand is None
    assert view.selection_counter.value == "Выбрано: 1"
    first = view.messages_list.controls[1]
    assert first.dismiss_direction == ft.DismissDirection.NONE

    second = view.messages_list.controls[2]
    second.content.on_tap(None)
    assert view.selection_counter.value == "Выбрано: 2"

    view._on_delete_selected()
    assert len(deleted) == 1
    assert set(deleted[0]) == {"m1", "m2"}
    assert view._selection_mode is False
    assert len(view.messages_list.controls) == 1  # только заголовок

    view.show_channel_history(
        "dj_1", "Daily Journal", [{"id": "m3", "topic": "dj_1", "title": "Третье"}]
    )
    row = view.messages_list.controls[1]
    row.on_dismiss(None)
    assert deleted[-1] == ["m3"]
    assert len(view.messages_list.controls) == 1

    view._on_delete_all()
    assert cleared == ["dj_1"]


def test_new_row_flashes_three_times(monkeypatch):
    """Новое уведомление при открытой истории трижды мигает фоном плашки."""
    flashes: list = []
    view = NotificationsView()
    view.set_channels([{"sender": "Daily Journal", "topic": "dj_1", "status": "active"}])
    view.show_channel_history("dj_1", "Daily Journal", [])
    view.add_channel_message({"topic": "dj_1", "id": "m1", "title": "Новое", "body": "Текст"})

    card = view.messages_list.controls[1].content.content
    monkeypatch.setattr(card, "update", lambda: flashes.append(card.bgcolor))

    async def _no_sleep(_seconds):
        """Не задерживает тест между вспышками."""

    monkeypatch.setattr(asyncio, "sleep", _no_sleep)
    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(view._flash_row("m1"))
    finally:
        loop.close()

    assert FLASH_CYCLES * FLASH_STEP_SECONDS * 2 == 3.0
    assert len(flashes) == 6
    assert flashes == [CHANNEL_ARROW_BG_HAS_MESSAGES, MODULE_DOCS_BG] * 3
