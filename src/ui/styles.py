"""Общие стили карточек: бирюзовые панели и основные кнопки."""

import flet as ft

MODULE_PANEL_BG = ft.Colors.TEAL_200
"""Фон подключённой панели модуля и оформленной подписки."""

MODULE_DOCS_BG = ft.Colors.TEAL_50
"""Светло-бирюзовый фон раскрытых справок и списка уведомлений."""

MODULE_PANEL_TEXT = ft.Colors.BLACK_87
"""Контрастный тёмный текст на бирюзовом фоне."""

MODULE_PANEL_TEXT_MUTED = ft.Colors.BLACK_54
"""Приглушённый текст на бирюзовом фоне."""

CARD_BUTTON_STYLE = ft.ButtonStyle(
    shape=ft.RoundedRectangleBorder(radius=10),
    padding=ft.Padding.symmetric(vertical=14),
)
"""Стиль основных кнопок карточек: «Открыть настройки», «Обновить модули», «Подписаться»."""

MODULE_BUTTON_STYLE = ft.ButtonStyle(
    shape=ft.RoundedRectangleBorder(radius=10),
    padding=ft.Padding.symmetric(horizontal=20, vertical=16),
)
"""Стиль кнопок внутри бирюзовых панелей модулей."""

CHANNEL_ARROW_ICON = ft.Colors.BLACK_87
"""Цвет тройной стрелки раскрытия списка уведомлений."""

CHANNEL_ARROW_BG_IDLE = ft.Colors.WHITE
"""Белый фон подложки стрелки, когда сообщений нет."""

CHANNEL_ARROW_BG_HAS_MESSAGES = ft.Colors.YELLOW_300
"""Жёлтый фон подложки стрелки, когда есть сообщения."""
