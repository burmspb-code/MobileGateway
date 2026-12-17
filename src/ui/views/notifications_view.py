"""Отображение push-уведомлений и каналов RuStore."""

from __future__ import annotations

import json
from datetime import datetime

import flet as ft

MAX_MESSAGES = 10
"""Сколько последних уведомлений хранится на экране."""


class NotificationsView(ft.Column):
    """Карточка с подпиской, кнопками приложений и историей сообщений."""

    def __init__(
        self,
        on_connect=None,
        on_connect_link=None,
        on_select_channel=None,
        on_disconnect=None,
    ):
        """Собирает кнопку «Подписаться», скрытые способы и пустую историю."""
        super().__init__()
        self.on_connect = on_connect
        self.on_connect_link = on_connect_link
        self.on_select_channel = on_select_channel
        self.on_disconnect = on_disconnect
        self.channels: list[dict] = []
        self._selected_topic = ""

        self.error_text = ft.Text("", size=12, color=ft.Colors.ERROR)
        self.messages_list = ft.Column(spacing=8)
        self.empty_text = ft.Text(
            "Сообщений пока нет",
            size=12,
            color=ft.Colors.ON_SURFACE_VARIANT,
        )
        self.messages_list.controls = [self.empty_text]

        self.channel_dot = ft.Container(
            width=12,
            height=12,
            border_radius=6,
            bgcolor=ft.Colors.GREY_400,
            tooltip="Нет данных о каналах",
        )
        self.subscribe_button = ft.FilledButton(
            "Подписаться",
            icon=ft.Icons.ADD,
            on_click=self._on_subscribe,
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
        self.channels_list = ft.Column(spacing=4)
        self.unsubscribe_button = ft.OutlinedButton(
            "Отписаться",
            icon=ft.Icons.LINK_OFF,
            visible=False,
            on_click=self._on_disconnect,
        )

        self.controls = [
            ft.Card(
                elevation=0,
                bgcolor=ft.Colors.SURFACE,
                shape=ft.RoundedRectangleBorder(
                    radius=16,
                    side=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT),
                ),
                content=ft.Container(
                    padding=16,
                    content=ft.Column(
                        spacing=8,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        controls=[
                            ft.Row(
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=[
                                    ft.Text(
                                        "Уведомления",
                                        size=18,
                                        weight=ft.FontWeight.W_600,
                                    ),
                                    self.channel_dot,
                                ],
                            ),
                            self.subscribe_button,
                            self.subscribe_actions,
                            self.link_actions,
                            self.channels_list,
                            self.error_text,
                            self.messages_list,
                            self.unsubscribe_button,
                        ],
                    ),
                ),
            )
        ]
        self.set_channels([])

    def set_channels(self, channels: list[dict] | None) -> None:
        """Обновляет индикатор и кнопки подписанных приложений."""
        self.channels = list(channels or [])
        active = [
            channel
            for channel in self.channels
            if channel.get("status", "active") == "active"
        ]
        if not self.channels:
            self.channel_dot.bgcolor = ft.Colors.GREY_400
            self.channel_dot.tooltip = "Нет данных о каналах"
        elif active:
            self.channel_dot.bgcolor = ft.Colors.GREEN_500
            self.channel_dot.tooltip = f"Активных каналов: {len(active)}"
        else:
            self.channel_dot.bgcolor = ft.Colors.RED_500
            self.channel_dot.tooltip = "Активных каналов нет"

        if self.channels:
            rows = []
            for channel in self.channels:
                topic = str(channel.get("topic", ""))
                sender = str(channel.get("sender") or "Без имени")
                provider = str(
                    channel.get("providerId") or channel.get("provider_id") or ""
                )
                label = f"{sender} · {provider}" if provider else sender
                tooltip = f"Источник: {provider}. Показать уведомления: {sender}"
                rows.append(
                    ft.TextButton(
                        label,
                        tooltip=tooltip,
                        on_click=lambda e, t=topic: self._select_channel(t),
                    )
                )
            self.channels_list.controls = rows
        else:
            self.channels_list.controls = [
                ft.Text(
                    "Нет подписок. Нажмите «Подписаться».",
                    size=12,
                    color=ft.Colors.ON_SURFACE_VARIANT,
                )
            ]

        if self._selected_topic and not any(
            channel.get("topic") == self._selected_topic for channel in self.channels
        ):
            self._selected_topic = ""
            self.unsubscribe_button.visible = False
            self._reset_history()
        self._safe_update()

    def show_channel_history(self, topic: str, sender: str, messages: list) -> None:
        """Раскрывает историю выбранного приложения и кнопку «Отписаться»."""
        self._selected_topic = topic
        self.unsubscribe_button.visible = True
        header = ft.Text(f"Уведомления: {sender}", size=13, weight=ft.FontWeight.W_600)
        rows = [self._build_message_row(dict(item)) for item in messages[:MAX_MESSAGES]]
        self.messages_list.controls = [header, *rows] if rows else [
            header,
            ft.Text("Сообщений пока нет", size=12),
        ]
        self._safe_update()

    def add_channel_message(self, message: dict) -> None:
        """Добавляет новое сообщение канала в начало списка на экране."""
        data = dict(message or {})
        title = data.get("title") or (
            f"{data.get('type', 'Уведомление')} — {data.get('sender', '')}"
        )
        if data.get("topic") != self._selected_topic:
            title = f"{data.get('sender', '')}: {title}"
        body = data.get("body") or json.dumps(
            {
                key: value
                for key, value in data.items()
                if key not in ("title", "body")
            },
            ensure_ascii=False,
        )
        self._prepend_row(self._build_message_row(title, body))

    def add_message(self, payload: dict | None) -> None:
        """Добавляет сообщение в начало списка и оставляет последние MAX_MESSAGES."""
        data = payload or {}
        title = data.get("title") or "Уведомление"
        body = data.get("body") or json.dumps(data.get("data") or {}, ensure_ascii=False)
        self._prepend_row(self._build_message_row(title, body))

    def set_error(self, message: str) -> None:
        """Показывает ошибку подключения в карточке уведомлений."""
        self.error_text.value = f"Ошибка: {message}"
        self._safe_update()

    def _build_message_row(self, message: dict | str, body: str = "") -> ft.Container:
        """Строит карточку одного сообщения с временем получения."""
        if isinstance(message, str):
            title, text = message, body
        else:
            title = message.get("title") or (
                f"{message.get('type', 'Уведомление')} — {message.get('sender', '')}"
            )
            text = message.get("body") or json.dumps(message, ensure_ascii=False)
        return ft.Container(
            padding=10,
            bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
            border_radius=8,
            content=ft.Column(
                spacing=4,
                controls=[
                    ft.Text(
                        f"{datetime.now():%H:%M:%S}  {title}",
                        size=13,
                        weight=ft.FontWeight.W_600,
                    ),
                    ft.Text(text, size=12, selectable=True),
                ],
            ),
        )

    def _reset_history(self) -> None:
        """Возвращает список сообщений к пустому состоянию."""
        self.messages_list.controls = [self.empty_text]

    def _prepend_row(self, row: ft.Container) -> None:
        """Вставляет сообщение первым, сохраняя заголовок выбранного канала."""
        if self.empty_text in self.messages_list.controls or not self.messages_list.controls:
            self.messages_list.controls = []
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
        self.error_text.value = ""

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
        self.error_text.value = ""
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
            self.unsubscribe_button.visible = False
            self._reset_history()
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
