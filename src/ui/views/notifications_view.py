"""Отображение push-уведомлений и каналов RuStore."""

from __future__ import annotations

import asyncio
import hashlib
import json
from datetime import datetime

import flet as ft

from src.ui.styles import (
    CARD_BUTTON_STYLE,
    CHANNEL_ARROW_BG_HAS_MESSAGES,
    CHANNEL_ARROW_BG_IDLE,
    CHANNEL_ARROW_ICON,
    CHEVRON_COLLAPSED,
    CHEVRON_EXPANDED,
    MODULE_DOCS_BG,
    MODULE_PANEL_BG,
    MODULE_PANEL_TEXT,
    MODULE_PANEL_TEXT_MUTED,
)

MAX_MESSAGES = 10
"""Сколько последних уведомлений хранится на экране."""

FLASH_CYCLES = 3
"""Сколько вспышек делает фон нового уведомления."""

FLASH_STEP_SECONDS = 0.5
"""Длительность одной смены фона: три цикла по две смены дают 3 секунды."""


class NotificationsView(ft.Column):
    """Карточка с подпиской, кнопками приложений и историей сообщений."""

    def __init__(
        self,
        on_connect=None,
        on_connect_link=None,
        on_select_channel=None,
        on_disconnect=None,
        on_open_message=None,
        on_delete_messages=None,
        on_clear_topic=None,
        on_unread_change=None,
    ):
        """Собирает кнопку «Подписаться», скрытые способы и пустую историю."""
        super().__init__()
        self.on_connect = on_connect
        self.on_connect_link = on_connect_link
        self.on_select_channel = on_select_channel
        self.on_disconnect = on_disconnect
        self.on_open_message = on_open_message
        self.on_delete_messages = on_delete_messages
        self.on_clear_topic = on_clear_topic
        self.on_unread_change = on_unread_change
        self.channels: list[dict] = []
        self._selected_topic = ""
        self._topics_with_messages: set[str] = set()
        self._read_topics: set[str] = set()
        self._current_messages: list[dict] = []
        self._selected_sender = ""
        self._selection_mode = False
        self._selected_ids: set[str] = set()
        self._row_ids: list[str] = []

        self.error_text = ft.Text(
            "", size=12, color=ft.Colors.ERROR, visible=False
        )
        self.messages_list = ft.Column(spacing=8)
        self.selection_counter = ft.Text("", size=12, color=MODULE_PANEL_TEXT)
        selection_button_style = ft.ButtonStyle(
            shape=CARD_BUTTON_STYLE.shape,
            padding=ft.Padding.symmetric(vertical=14, horizontal=4),
            text_style=ft.TextStyle(size=12),
        )
        self.delete_selected_button = ft.FilledButton(
            "Удалить выбранные",
            on_click=self._on_delete_selected,
            style=selection_button_style,
            expand=True,
        )
        self.delete_all_button = ft.FilledButton(
            "Удалить все",
            on_click=self._on_delete_all,
            style=selection_button_style,
            expand=True,
        )
        self.cancel_selection_button = ft.FilledButton(
            "Отмена",
            on_click=self._on_cancel_selection,
            style=selection_button_style,
        )
        self.selection_bar = ft.Column(
            spacing=6,
            visible=False,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Row(
                    spacing=6,
                    controls=[
                        self.delete_selected_button,
                        self.delete_all_button,
                    ],
                ),
                self.cancel_selection_button,
                self.selection_counter,
            ],
        )
        self.history_panel = ft.Container(
            padding=8,
            border_radius=8,
            visible=False,
            content=ft.Column(
                spacing=8,
                controls=[self.selection_bar, self.messages_list],
            ),
        )

        self.subscribe_button = ft.FilledButton(
            "Подписаться",
            icon=ft.Icons.ADD,
            on_click=self._on_subscribe,
            style=CARD_BUTTON_STYLE,
        )
        self.qr_button = ft.OutlinedButton(
            "По QR-коду",
            icon=ft.Icons.QR_CODE_SCANNER,
            visible=False,
            on_click=self._on_qr,
        )
        self.link_mode_button = ft.OutlinedButton(
            "По ссылке",
            icon=ft.Icons.LINK,
            visible=False,
            on_click=self._on_link_mode,
        )
        self.subscribe_actions = ft.Row(
            wrap=True,
            spacing=8,
            visible=False,
            controls=[self.qr_button, self.link_mode_button],
        )
        self.link_field = ft.TextField(
            label="Ссылка подключения",
            hint_text="https://entry.mibdev.crazedns.ru/app/push/link/?d=...",
            text_size=12,
            visible=False,
        )
        self.link_button = ft.OutlinedButton(
            "Подключиться",
            icon=ft.Icons.CHECK,
            visible=False,
            on_click=self._on_connect_link,
        )
        self.link_cancel_button = ft.TextButton(
            "Отмена",
            visible=False,
            on_click=self._on_cancel_link,
        )
        self.link_actions = ft.Column(
            spacing=6,
            visible=False,
            controls=[
                self.link_field,
                ft.Row(
                    spacing=8,
                    controls=[self.link_button, self.link_cancel_button],
                ),
            ],
        )
        self.channels_list = ft.Column(
            spacing=4,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )
        self.unsubscribe_button = ft.FilledButton(
            "Отписаться",
            icon=ft.Icons.LINK_OFF,
            visible=False,
            on_click=self._on_disconnect,
            style=CARD_BUTTON_STYLE,
        )
        self.unsubscribe_container = ft.Container(
            visible=False,
            bgcolor=MODULE_PANEL_BG,
            content=self.unsubscribe_button,
        )
        self.channel_history = ft.Column(
            spacing=0,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=[
                self.channels_list,
                self.history_panel,
                self.unsubscribe_container,
            ],
        )
        self.subscribe_panel = ft.Column(
            spacing=4,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=[
                self.subscribe_button,
                self.subscribe_actions,
                self.link_actions,
                self.error_text,
                self.channel_history,
            ],
        )
        self.controls = [self.subscribe_panel]
        self.set_channels([])

    def set_channels(self, channels: list[dict] | None) -> None:
        """Обновляет кнопки подписанных приложений и их статус."""
        self.channels = list(channels or [])
        active_topics = {str(channel.get("topic", "")) for channel in self.channels}
        self._topics_with_messages.intersection_update(active_topics)
        self._read_topics.intersection_update(active_topics)
        if self._selected_topic and self._selected_topic not in active_topics:
            self._selected_topic = ""
            self._set_unsubscribe_visible(False)
            self._reset_history()
        if self.channels:
            ordered = sorted(
                self.channels,
                key=lambda channel: str(channel.get("topic", "")) == self._selected_topic,
            )
            self.channels_list.controls = [
                self._build_channel_button(channel) for channel in ordered
            ]
        else:
            self.channels_list.controls = [
                ft.Text(
                    "Нет подписок. Нажмите «Подписаться».",
                    size=12,
                    color=ft.Colors.ON_SURFACE_VARIANT,
                )
            ]
        self._notify_unread()
        self._safe_update()

    def has_unread_messages(self) -> bool:
        """Сообщает, есть ли непрочитанные уведомления от подписанных приложений."""
        return any(
            topic in self._topics_with_messages and topic not in self._read_topics
            for topic in self._topics_with_messages
        )

    def _notify_unread(self) -> None:
        """Передаёт состояние непрочитанных уведомлений каркасу."""
        if self.on_unread_change is not None:
            self.on_unread_change(self.has_unread_messages())

    def _set_unsubscribe_visible(self, visible: bool) -> None:
        """Показывает или скрывает кнопку отписки вместе с её подложкой."""
        self.unsubscribe_button.visible = visible
        self.unsubscribe_container.visible = visible

    def _build_channel_button(self, channel: dict) -> ft.TextButton:
        """Строит кнопку приложения со стрелкой и признаком новых сообщений."""
        topic = str(channel.get("topic", ""))
        sender = str(channel.get("sender") or "Без имени")
        provider = str(channel.get("providerId") or channel.get("provider_id") or "")
        active = channel.get("status", "active") == "active"
        text_color = MODULE_PANEL_TEXT if active else ft.Colors.BLACK_54
        has_unread = (
            topic in self._topics_with_messages and topic not in self._read_topics
        )
        arrow_hint = "Есть новые сообщения" if has_unread else "Новых сообщений нет"
        arrow_bg = (
            CHANNEL_ARROW_BG_HAS_MESSAGES if has_unread else CHANNEL_ARROW_BG_IDLE
        )
        joined = self._selected_topic == topic and self.history_panel.visible
        arrow_action = "Свернуть список уведомлений" if joined else "Раскрыть список уведомлений"
        arrow = ft.Container(
            width=22,
            height=22,
            border_radius=11,
            bgcolor=arrow_bg,
            alignment=ft.Alignment.CENTER,
            content=ft.Icon(
                CHEVRON_EXPANDED if joined else CHEVRON_COLLAPSED,
                size=16,
                color=CHANNEL_ARROW_ICON,
            ),
            tooltip=f"{arrow_hint}. {arrow_action}",
        )
        tooltip = (
            f"{arrow_hint}. Источник: {provider}. Показать уведомления: {sender}"
            if provider
            else f"{arrow_hint}. Показать уведомления: {sender}"
        )
        radius = (
            ft.BorderRadius(top_left=8, top_right=8, bottom_left=0, bottom_right=0)
            if joined
            else 8
        )
        return ft.TextButton(
            content=ft.Row(
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    arrow,
                    ft.Text(
                        sender,
                        size=13,
                        weight=ft.FontWeight.W_500,
                        color=text_color,
                        no_wrap=True,
                    ),
                ],
            ),
            tooltip=tooltip,
            style=ft.ButtonStyle(
                bgcolor=MODULE_PANEL_BG if active else ft.Colors.GREY_300,
                color=text_color,
                shape=ft.RoundedRectangleBorder(radius=radius),
                padding=ft.Padding.symmetric(horizontal=12, vertical=10),
            ),
            on_click=lambda e, t=topic: self._select_channel(t),
        )

    def show_channel_history(self, topic: str, sender: str, messages: list) -> None:
        """Раскрывает историю выбранного приложения и гасит индикатор новых."""
        self._selected_topic = topic
        self._selected_sender = sender
        self._read_topics.add(topic)
        self._current_messages = [dict(item) for item in messages]
        self._selection_mode = False
        self._selected_ids.clear()
        self._set_unsubscribe_visible(True)
        self.history_panel.bgcolor = MODULE_PANEL_BG
        self.history_panel.visible = True
        self.history_panel.margin = ft.Margin(top=-4)
        self.history_panel.border_radius = ft.BorderRadius(
            top_left=0, top_right=0, bottom_left=0, bottom_right=0
        )
        self.unsubscribe_container.border_radius = ft.BorderRadius(
            top_left=0, top_right=0, bottom_left=8, bottom_right=8
        )
        if self._current_messages:
            self._topics_with_messages.add(topic)
        self._rebuild_rows()
        self.set_channels(self.channels)
        self._safe_update()

    def add_channel_message(self, message: dict) -> None:
        """Добавляет новое сообщение канала в начало списка на экране."""
        data = dict(message or {})
        topic = str(data.get("topic") or "")
        if topic:
            self._topics_with_messages.add(topic)
            history_open = topic == self._selected_topic and self.history_panel.visible
            if not history_open:
                self._read_topics.discard(topic)
            self.set_channels(self.channels)
        if topic and topic == self._selected_topic:
            self._current_messages.insert(0, data)
            self._current_messages = self._current_messages[:MAX_MESSAGES]
            self._rebuild_rows()
            if history_open:
                message_id, _, _ = self._message_identity(data, "")
                self._start_flash(message_id)

    def add_message(self, payload: dict | None) -> None:
        """Добавляет сообщение в начало списка и оставляет последние MAX_MESSAGES."""
        data = payload or {}
        title = data.get("title") or "Уведомление"
        body = data.get("body") or json.dumps(data.get("data") or {}, ensure_ascii=False)
        self._prepend_row(self._build_message_row(title, body))

    def set_error(self, message: str) -> None:
        """Показывает краткую ошибку подключения, подробности остаются в логах."""
        self.error_text.value = "Ошибка подключения"
        self.error_text.visible = True
        self._safe_update()

    def _clear_error(self) -> None:
        """Скрывает сообщение об ошибке после отмены или очистки ввода."""
        self.error_text.value = ""
        self.error_text.visible = False

    @staticmethod
    def _message_identity(message: dict | str, body: str) -> tuple[str, str, str]:
        """Возвращает стабильный ID, заголовок и текст плашки уведомления."""
        if isinstance(message, str):
            title, text = message, body
            message_id = hashlib.sha1(f"{title}|{text}".encode()).hexdigest()
        else:
            title = message.get("title") or (
                f"{message.get('type', 'Уведомление')} — {message.get('sender', '')}"
            )
            text = message.get("body") or json.dumps(
                {k: v for k, v in message.items() if k not in ("title", "body", "id")},
                ensure_ascii=False,
            )
            raw = "|".join(
                (
                    str(message.get("topic", "")),
                    str(message.get("task_id", "")),
                    str(message.get("deadline", "")),
                )
            )
            message_id = str(message.get("id") or hashlib.sha1(raw.encode()).hexdigest())
        return message_id, str(title), str(text)

    @staticmethod
    def _message_stamp(message: dict | str) -> str:
        """Возвращает время получения сообщения в LocalTime."""
        if isinstance(message, dict) and message.get("received_at"):
            try:
                return (
                    datetime.fromisoformat(str(message["received_at"]))
                    .astimezone()
                    .strftime("%H:%M:%S")
                )
            except ValueError:
                pass
        return f"{datetime.now():%H:%M:%S}"

    def _rebuild_rows(self) -> None:
        """Перестраивает плашки истории с учётом режима выбора."""
        controls: list[ft.Control] = []
        if self._selected_topic:
            controls.append(
                ft.Text(
                    f"Уведомления: {self._selected_sender}",
                    size=13,
                    weight=ft.FontWeight.W_600,
                    color=MODULE_PANEL_TEXT,
                )
            )
        visible_messages = self._current_messages[:MAX_MESSAGES]
        self._row_ids = [self._message_identity(item, "")[0] for item in visible_messages]
        controls.extend(self._build_message_row(item) for item in visible_messages)
        self.messages_list.controls = controls
        self.selection_bar.visible = self._selection_mode
        self.selection_counter.value = (
            f"Выбрано: {len(self._selected_ids)}" if self._selection_mode else ""
        )
        self.delete_selected_button.disabled = not self._selected_ids
        self._safe_update()

    def _start_flash(self, message_id: str) -> None:
        """Запускает анимацию вспышки в текущем event loop, если он есть."""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        loop.create_task(self._flash_row(message_id))

    async def _flash_row(self, message_id: str) -> None:
        """Подсвечивает новое уведомление тремя вспышками фона."""
        if message_id not in self._row_ids:
            return
        index = 1 + self._row_ids.index(message_id)  # строка 0 — заголовок
        for _ in range(FLASH_CYCLES):
            for color in (CHANNEL_ARROW_BG_HAS_MESSAGES, MODULE_DOCS_BG):
                try:
                    row = self.messages_list.controls[index]
                    card = row.content.content
                    card.bgcolor = color
                    card.update()
                except Exception:
                    return
                await asyncio.sleep(FLASH_STEP_SECONDS)

    def _build_message_row(self, message: dict | str, body: str = "") -> ft.Dismissible:
        """Строит интерактивную плашку: тап, свайп влево и долгое нажатие."""
        message_id, title, text = self._message_identity(message, body)
        selected = message_id in self._selected_ids
        row_content = ft.Column(
            spacing=4,
            expand=True,
            controls=[
                ft.Text(
                    f"{self._message_stamp(message)}  {title}",
                    size=13,
                    weight=ft.FontWeight.W_600,
                    color=MODULE_PANEL_TEXT,
                ),
                ft.Text(
                    text,
                    size=12,
                    color=MODULE_PANEL_TEXT_MUTED,
                ),
            ],
        )
        controls: list[ft.Control] = []
        if self._selection_mode:
            controls.append(
                ft.Icon(
                    ft.Icons.CHECK_BOX if selected else ft.Icons.CHECK_BOX_OUTLINE_BLANK,
                    size=18,
                    color=MODULE_PANEL_TEXT,
                )
            )
        controls.append(row_content)
        card = ft.Container(
            padding=10,
            expand=True,
            ink=True,
            bgcolor=ft.Colors.TEAL_100 if selected else MODULE_DOCS_BG,
            border_radius=8,
            content=ft.Row(
                expand=True,
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.START,
                controls=controls,
            ),
        )
        gesture = ft.GestureDetector(
            content=card,
            expand=True,
            on_tap=lambda e, mid=message_id: self._on_row_tap(mid),
            on_long_press=lambda e, mid=message_id: self._on_row_long_press(mid),
        )
        return ft.Dismissible(
            content=gesture,
            expand=True,
            background=ft.Container(
                bgcolor=ft.Colors.RED_900,
                alignment=ft.Alignment.CENTER_RIGHT,
                padding=ft.Padding(left=0, top=0, right=16, bottom=0),
                content=ft.Icon(ft.Icons.DELETE, color=ft.Colors.WHITE),
            ),
            dismiss_direction=(
                ft.DismissDirection.NONE
                if self._selection_mode
                else ft.DismissDirection.END_TO_START
            ),
            on_dismiss=lambda e, mid=message_id: self._on_row_dismiss(mid),
        )

    def _on_row_tap(self, message_id: str) -> None:
        """Открывает сообщение на весь экран или переключает выделение."""
        if self._selection_mode:
            if message_id in self._selected_ids:
                self._selected_ids.discard(message_id)
            else:
                self._selected_ids.add(message_id)
            self._rebuild_rows()
            return
        item = next(
            (
                item
                for item in self._current_messages
                if self._message_identity(item, "")[0] == message_id
            ),
            None,
        )
        if item is not None and self.on_open_message is not None:
            self.on_open_message(item)

    def _on_row_long_press(self, message_id: str) -> None:
        """Включает режим выбора нескольких уведомлений."""
        self._selection_mode = True
        self._selected_ids.add(message_id)
        self._rebuild_rows()

    def _on_row_dismiss(self, message_id: str) -> None:
        """Удаляет уведомление при свайпе влево."""
        if self._selection_mode:
            return
        self._current_messages = [
            item
            for item in self._current_messages
            if self._message_identity(item, "")[0] != message_id
        ]
        self._rebuild_rows()
        if self.on_delete_messages is not None:
            self.on_delete_messages([message_id])

    def _on_delete_selected(self, e=None) -> None:
        """Удаляет выбранные уведомления и выходит из режима выбора."""
        ids = list(self._selected_ids)
        if not ids:
            return
        self.cancel_selection()
        self._current_messages = [
            item
            for item in self._current_messages
            if self._message_identity(item, "")[0] not in ids
        ]
        self._rebuild_rows()
        if self.on_delete_messages is not None:
            self.on_delete_messages(ids)

    def _on_delete_all(self, e=None) -> None:
        """Очищает всю историю выбранного приложения."""
        topic = self._selected_topic
        if not topic:
            return
        self.cancel_selection()
        self._current_messages = []
        self._rebuild_rows()
        if self.on_clear_topic is not None:
            self.on_clear_topic(topic)

    def _on_cancel_selection(self, e=None) -> None:
        """Отменяет режим выбора."""
        self.cancel_selection()

    def cancel_selection(self) -> bool:
        """Сбрасывает режим выбора; возвращает True, если он был активен."""
        if not self._selection_mode:
            return False
        self._selection_mode = False
        self._selected_ids.clear()
        self._rebuild_rows()
        return True

    def _reset_history(self) -> None:
        """Возвращает список сообщений к пустому состоянию."""
        self._current_messages = []
        self._selected_sender = ""
        self._selection_mode = False
        self._selected_ids.clear()
        self.messages_list.controls = []
        self.selection_bar.visible = False
        self.history_panel.bgcolor = None
        self.history_panel.visible = False
        self.history_panel.margin = 0
        self.history_panel.border_radius = 8

    def _prepend_row(self, row: ft.Control) -> None:
        """Вставляет сообщение первым, сохраняя заголовок выбранного канала."""
        index = (
            1
            if self.messages_list.controls
            and isinstance(self.messages_list.controls[0], ft.Text)
            else 0
        )
        self.messages_list.controls.insert(index, row)
        self.messages_list.controls = self.messages_list.controls[:MAX_MESSAGES]
        self._safe_update()

    def _on_subscribe(self, e) -> None:
        """Раскрывает или скрывает способы подключения по QR-коду и ссылке."""
        show = not self.subscribe_actions.visible
        self.subscribe_actions.visible = show
        self.qr_button.visible = show
        self.link_mode_button.visible = show
        if not show:
            self._hide_link_actions()
        self._safe_update()

    def _hide_link_actions(self) -> None:
        """Скрывает поле ссылки и кнопку подтверждения подключения."""
        self.link_actions.visible = False
        self.link_field.visible = False
        self.link_button.visible = False
        self.link_cancel_button.visible = False
        self.link_field.value = ""
        self._clear_error()

    def _on_qr(self, e) -> None:
        """Скрывает меню подписки и открывает сканер через колбэк."""
        self.subscribe_actions.visible = False
        self.qr_button.visible = False
        self.link_mode_button.visible = False
        self._hide_link_actions()
        self._safe_update()
        if self.on_connect is not None:
            self.on_connect()

    def _on_link_mode(self, e) -> None:
        """Показывает поле ссылки и кнопку подтверждения подключения."""
        self.subscribe_actions.visible = False
        self.qr_button.visible = False
        self.link_mode_button.visible = False
        self.link_actions.visible = True
        self.link_field.visible = True
        self.link_button.visible = True
        self.link_cancel_button.visible = True
        self._safe_update()

    def _on_cancel_link(self, e) -> None:
        """Возвращает панель к первоначальному виду после ввода ссылки."""
        self.link_actions.visible = False
        self.link_field.visible = False
        self.link_button.visible = False
        self.link_cancel_button.visible = False
        self.link_field.value = ""
        self._clear_error()
        self.subscribe_actions.visible = False
        self.qr_button.visible = False
        self.link_mode_button.visible = False
        self._safe_update()

    def _on_connect_link(self, e) -> None:
        """Передаёт вставленную ссылку подключения колбэку каркаса."""
        link = (self.link_field.value or "").strip()
        if not link:
            self.set_error("Вставьте ссылку подключения")
            return
        if self.on_connect_link is not None:
            self.on_connect_link(link)

    def _select_channel(self, topic: str) -> None:
        """Раскрывает историю приложения или сворачивает её при повторном нажатии."""
        if topic == self._selected_topic:
            self._selected_topic = ""
            self._set_unsubscribe_visible(False)
            self._reset_history()
            self.set_channels(self.channels)
            self._safe_update()
            return
        if self.on_select_channel is not None:
            self.on_select_channel(topic)

    def _on_disconnect(self, e) -> None:
        """Запрашивает отписку от выбранного приложения."""
        if self.on_disconnect is not None and self._selected_topic:
            self.on_disconnect(self._selected_topic)

    def _safe_update(self) -> None:
        """Обновляет экран, игнорируя ошибку вне активной страницы."""
        try:
            self.update()
        except RuntimeError:
            pass
