"""Главный рабочий экран: статус подключения и динамические модули."""


import flet as ft

from src.core.app_log import LOGGER
from src.ui.styles import (
    CARD_BUTTON_STYLE,
    CHANNEL_ARROW_BG_HAS_MESSAGES,
    CHANNEL_ARROW_ICON,
    CHEVRON_COLLAPSED,
    CHEVRON_EXPANDED,
    MODULE_BUTTON_STYLE,
    MODULE_DOCS_BG,
    MODULE_PANEL_BG,
    MODULE_PANEL_TEXT,
    MODULE_PANEL_TEXT_MUTED,
)
from src.ui.views.notifications_view import NotificationsView


class HomeView(ft.Column):
    """Главный экран: статус подключения и динамические модули."""

    def __init__(self, on_open_settings, on_check_health, on_refresh_capabilities=None, 
                 on_health_check_specific=None, on_security_report=None,
                 on_camera_status=None, on_camera_events=None, on_camera_control=None,
                 on_open_module=None, on_connect_module=None,
                 on_push_connect=None, on_push_connect_link=None,
                 on_push_select_channel=None, on_push_disconnect=None,
                 on_push_open_message=None, on_push_delete_messages=None,
                 on_push_clear_topic=None):
        """Собирает карточку подключения и динамические модули."""
        super().__init__()
        self.on_open_settings = on_open_settings
        self.on_check_health = on_check_health
        self.on_open_module = on_open_module
        self.on_connect_module = on_connect_module
        self._installed_modules: frozenset[str] = frozenset()
        self._supported_modules: frozenset[str] = frozenset()
        self.on_refresh_capabilities = on_refresh_capabilities
        self.on_health_check_specific = on_health_check_specific
        self.on_security_report = on_security_report
        self.on_camera_status = on_camera_status
        self.on_camera_events = on_camera_events
        self.on_camera_control = on_camera_control
        self._has_connection = False
        self.expand = True
        self.spacing = 16
        self.scroll = ft.ScrollMode.AUTO
        # Растягиваем все карточки на всю ширину экрана
        self.horizontal_alignment = ft.CrossAxisAlignment.STRETCH

        # Состояние подключения
        self.status_dot = ft.Container(
            width=14,
            height=14,
            border_radius=7,
            bgcolor=ft.Colors.GREY_400,
            tooltip="Не настроено",
        )
        self.status_badge = ft.Container(
            content=self.status_dot,
            padding=0,
        )
        self.notification_dot = ft.Container(
            width=14,
            height=14,
            border_radius=7,
            bgcolor=ft.Colors.GREY_400,
            tooltip="Нет непрочитанных уведомлений",
        )
        self.notification_badge = ft.Container(
            content=self.notification_dot,
            padding=0,
        )

        self.connection_details = ft.Text(
            "Адрес сервера не задан. Откройте настройки для подключения.",
            size=14,
            color=ft.Colors.ON_SURFACE_VARIANT,
        )
        self.action_result_text = ft.Text(
            "",
            size=13,
            color=ft.Colors.ON_SURFACE_VARIANT,
        )

        # Динамические модули
        # Push-уведомления RuStore
        self.notifications_view = NotificationsView(
            on_connect=on_push_connect,
            on_connect_link=on_push_connect_link,
            on_select_channel=on_push_select_channel,
            on_disconnect=on_push_disconnect,
            on_open_message=on_push_open_message,
            on_delete_messages=on_push_delete_messages,
            on_clear_topic=on_push_clear_topic,
            on_unread_change=self._update_notification_badge,
        )

        self.modules_container = ft.Column(spacing=16)
        self.module_panels = ft.Column(spacing=12)
        self.refresh_button = ft.FilledButton(
            "Обновить модули",
            icon=ft.Icons.REFRESH,
            on_click=self._on_refresh_capabilities,
            style=CARD_BUTTON_STYLE,
        )
        self.loading_text = ft.Text(
            "Загрузка модулей...",
            size=14,
            color=ft.Colors.ON_SURFACE_VARIANT,
        )

        # Изначально показываем загрузку
        self.controls = [
            self._build_connection_card(),
            self._build_section_card(
                "Уведомления", self.notifications_view, header_extra=self.notification_badge
            ),
            self._build_section_card(
                "Модули",
                ft.Column(
                    spacing=8,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    controls=[
                        self.refresh_button,
                        self.loading_text,
                        self.modules_container,
                        self.module_panels,
                    ],
                ),
            ),
        ]

    def _build_section_card(self, title: str, body: ft.Control, *, header_extra=None):
        """Строит свёрнутую по умолчанию карточку раздела с двойным шевроном."""
        body.visible = False
        chevron = ft.IconButton(
            icon=CHEVRON_COLLAPSED,
            icon_size=18,
            icon_color=CHANNEL_ARROW_ICON,
            tooltip="Развернуть раздел",
            visual_density=ft.VisualDensity.COMPACT,
            padding=ft.Padding(left=0, top=0, right=0, bottom=0),
            on_click=lambda e: self._toggle_section(body, chevron),
        )
        title_button = ft.TextButton(
            content=ft.Text(
                title,
                size=18,
                weight=ft.FontWeight.W_600,
                color=ft.Colors.ON_SURFACE,
            ),
            style=ft.ButtonStyle(
                shape=ft.RoundedRectangleBorder(radius=8),
                padding=ft.Padding(left=4, top=8, right=0, bottom=8),
            ),
            on_click=lambda e: self._toggle_section(body, chevron),
        )
        title_row = ft.Row(
            spacing=0,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[title_button, chevron],
        )
        header_controls = (
            [title_row, header_extra] if header_extra is not None else [title_row]
        )
        return ft.Card(
            elevation=0,
            bgcolor=ft.Colors.SURFACE,
            shape=ft.RoundedRectangleBorder(
                radius=16,
                side=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT),
            ),
            content=ft.Container(
                padding=16,
                content=ft.Column(
                    spacing=12,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    controls=[
                        ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=header_controls,
                        ),
                        body,
                    ],
                ),
            ),
        )

    def _toggle_section(self, body: ft.Control, chevron: ft.IconButton):
        """Раскрывает или сворачивает раздел главного экрана."""
        expanded = not body.visible
        body.visible = expanded
        chevron.icon = CHEVRON_EXPANDED if expanded else CHEVRON_COLLAPSED
        chevron.tooltip = "Свернуть раздел" if expanded else "Развернуть раздел"
        LOGGER.debug("section_toggled", expanded=expanded)
        self._safe_update()

    def _update_notification_badge(self, has_unread: bool):
        """Показывает жёлтый кружок при непрочитанных уведомлениях, иначе серый."""
        self.notification_dot.bgcolor = (
            CHANNEL_ARROW_BG_HAS_MESSAGES if has_unread else ft.Colors.GREY_400
        )
        self.notification_dot.tooltip = (
            "Есть непрочитанные уведомления"
            if has_unread
            else "Нет непрочитанных уведомлений"
        )
        self._safe_update()

    def _build_connection_card(self):
        """Строит карточку подключения со статусом и раскрытием."""
        body = ft.Column(
            spacing=12,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=[
                self.connection_details,
                self.action_result_text,
                ft.FilledButton(
                    "Открыть настройки",
                    icon=ft.Icons.SETTINGS,
                    on_click=self._open_settings,
                    style=CARD_BUTTON_STYLE,
                ),
            ],
        )
        return self._build_section_card(
            "Подключение к серверу", body, header_extra=self.status_badge
        )

    def set_capabilities(self, capabilities: list, modules_info: dict | None = None):
        """Обновляет главный экран: только панели модулей и краткая сводка."""
        self.modules_container.controls = []

        if modules_info and "error" in modules_info:
            self.modules_container.controls.append(
                ft.Text(
                    f"Ошибка загрузки модулей: {modules_info['error']}",
                    size=12,
                    color=ft.Colors.ERROR,
                )
            )
        elif modules_info and modules_info.get("modules"):
            self.modules_container.controls.append(
                ft.Text(
                    f"Модулей: {modules_info.get('total', 0)} "
                    f"(включено: {modules_info.get('enabled', 0)})",
                    size=12,
                    color=ft.Colors.ON_SURFACE_VARIANT,
                    italic=True,
                )
            )
        elif not capabilities:
            self.modules_container.controls.append(
                ft.Text(
                    "Нет доступных модулей.",
                    size=14,
                    color=ft.Colors.ON_SURFACE_VARIANT,
                )
            )

        self.module_panels.controls = []
        if modules_info and modules_info.get("modules"):
            self.module_panels.controls = [
                self._build_module_panel(module) for module in modules_info["modules"]
            ]

        self.loading_text.visible = False
        self._safe_update()

    def set_installed_modules(self, names):
        """Запоминает подключённые модули для отрисовки их панелей."""
        self._installed_modules = frozenset(names)

    def set_supported_modules(self, names):
        """Запоминает модули, для которых есть локальные рабочие окна."""
        self._supported_modules = frozenset(names)

    def _async_handler(self, callback, *args):
        """Создаёт обработчик события Flet для асинхронного колбэка."""

        async def handler(e=None):
            """Вызывает колбэк с сохранёнными аргументами и ждёт завершения."""
            await callback(*args)

        return handler

    async def _open_module(self, name: str):
        """Открывает рабочее окно модуля через колбэк каркаса."""
        if self.on_open_module is not None:
            self.on_open_module(name)

    async def _connect_module(self, name: str):
        """Передаёт подключение модуля каркасу приложения."""
        if self.on_connect_module is not None:
            self.on_connect_module(name)

    def _module_action(self, name: str):
        """Возвращает подпись, иконку, обработчик и аргументы действия панели."""
        if name not in self._installed_modules:
            if name not in self._supported_modules:
                return "Не поддерживается", ft.Icons.BLOCK, None, ()
            return "Подключить", ft.Icons.LINK, self._connect_module, (name,)
        if name == "health":
            return (
                "Диагностика",
                ft.Icons.MONITOR_HEART,
                self._open_module,
                ("health",),
            )
        if name == "camera":
            return "Работа с камерой", ft.Icons.CAMERA_ALT, self._open_module, (name,)
        return "Установить", ft.Icons.BUILD, None, ()

    def _build_module_panel(self, module: dict):
        """Строит панель модуля с рабочим действием и описанием."""
        action_title, action_icon, action_handler, action_args = self._module_action(
            module.get("name", "")
        )
        module_name = module.get("name", "")
        connected = module_name in self._installed_modules
        panel_bg = MODULE_PANEL_BG if connected else ft.Colors.GREY_300
        panel_text = MODULE_PANEL_TEXT if connected else ft.Colors.BLACK_54
        panel_title = (
            "Здоровье сервера"
            if module_name == "health"
            else module.get("title") or module_name or "Без названия"
        )
        user_description = (
            module.get("client_description")
            or module.get("description")
            or "Описание отсутствует."
        )
        docs_text = ft.Text(
            module.get("instructions") or "Документация отсутствует.",
            size=12,
            color=MODULE_PANEL_TEXT_MUTED,
            no_wrap=False,
            selectable=True,
        )
        docs_section = ft.Container(
            padding=12,
            bgcolor=MODULE_DOCS_BG,
            border_radius=8,
            visible=False,
            content=ft.Column(
                spacing=6,
                controls=[
                    ft.Text(
                        "Документация",
                        size=12,
                        weight=ft.FontWeight.W_600,
                        color=MODULE_PANEL_TEXT,
                    ),
                    docs_text,
                ],
            ),
        )
        return ft.Container(
            padding=12,
            bgcolor=panel_bg,
            border_radius=8,
            content=ft.Column(
                spacing=8,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    ft.Text(
                        panel_title,
                        size=14,
                        weight=ft.FontWeight.W_600,
                        color=panel_text,
                        no_wrap=False,
                    ),
                    ft.Text(
                        user_description,
                        size=12,
                        color=panel_text,
                    ),
                    ft.Row(
                        controls=[
                            ft.FilledButton(
                                action_title,
                                icon=action_icon,
                                disabled=action_handler is None,
                                bgcolor=(
                                    ft.Colors.GREY_400 if action_handler is None else None
                                ),
                                color=(
                                    MODULE_PANEL_TEXT if action_handler is None else None
                                ),
                                style=MODULE_BUTTON_STYLE,
                                expand=True,
                                on_click=(
                                    self._async_handler(action_handler, *action_args)
                                    if action_handler is not None
                                    else None
                                ),
                            ),
                        ],
                    ),
                    docs_section,
                ],
            ),
        )

    def _build_capability_card(self, capability):
        """Строит карточку возможности модуля."""
        # Определяем специфичное поведение для разных типов возможностей
        if capability.key == "health_status":
            button = ft.FilledTonalButton(
                "Проверить здоровье",
                on_click=self._async_handler(self._on_health_check),
                style=ft.ButtonStyle(
                    shape=ft.RoundedRectangleBorder(radius=10),
                    padding=ft.Padding.symmetric(vertical=12),
                ),
            )
        elif capability.key.startswith("health_check_"):
            check_name = capability.key.replace("health_check_", "")
            button = ft.FilledTonalButton(
                f"Проверить {check_name}",
                on_click=self._async_handler(
                    self._on_health_check_specific, check_name
                ),
                style=ft.ButtonStyle(
                    shape=ft.RoundedRectangleBorder(radius=10),
                    padding=ft.Padding.symmetric(vertical=12),
                ),
            )
        elif capability.key == "security_report":
            button = ft.FilledTonalButton(
                "Отчёт безопасности",
                on_click=self._async_handler(self._on_security_report),
                style=ft.ButtonStyle(
                    shape=ft.RoundedRectangleBorder(radius=10),
                    padding=ft.Padding.symmetric(vertical=12),
                ),
            )
        elif capability.key == "camera_status":
            button = ft.FilledTonalButton(
                "Статус камеры",
                on_click=self._async_handler(self._on_camera_status),
                style=ft.ButtonStyle(
                    shape=ft.RoundedRectangleBorder(radius=10),
                    padding=ft.Padding.symmetric(vertical=12),
                ),
            )
        elif capability.key == "camera_events":
            button = ft.FilledTonalButton(
                "События камеры",
                on_click=self._async_handler(self._on_camera_events),
                style=ft.ButtonStyle(
                    shape=ft.RoundedRectangleBorder(radius=10),
                    padding=ft.Padding.symmetric(vertical=12),
                ),
            )
        elif capability.key == "camera_control":
            button = ft.FilledTonalButton(
                "Управление камерой",
                on_click=self._async_handler(self._on_camera_control),
                style=ft.ButtonStyle(
                    shape=ft.RoundedRectangleBorder(radius=10),
                    padding=ft.Padding.symmetric(vertical=12),
                ),
            )
        else:
            # Заглушка для неизвестных возможностей
            button = ft.FilledTonalButton(
                capability.title,
                on_click=lambda e: self._on_capability_click(capability),
                style=ft.ButtonStyle(
                    shape=ft.RoundedRectangleBorder(radius=10),
                    padding=ft.Padding.symmetric(vertical=12),
                ),
            )

        card = ft.Card(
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
                        ft.Text(
                            capability.title,
                            size=16,
                            weight=ft.FontWeight.W_600,
                        ),
                        ft.Text(
                            capability.description,
                            size=14,
                            color=ft.Colors.ON_SURFACE_VARIANT,
                        ),
                        button,
                    ],
                ),
            ),
        )
        return card

    def _on_capability_click(self, capability):
        """Обрабатывает клик по возможности модуля."""
        # Заглушка - в реальном приложении здесь будет вызов соответствующего API
        self._show_message(f"Заглушка: {capability.title} - {capability.description}")

    async def _on_refresh_capabilities(self, e):
        """Обновляет список модулей и возможностей."""
        if self.on_refresh_capabilities is None or not self._has_connection:
            return

        self.loading_text.visible = True
        self.refresh_button.disabled = True
        self._safe_update()
        try:
            # Вызываем колбэк для обновления capabilities
            await self.on_refresh_capabilities()
        except Exception as error:
            self.set_capabilities([], {"error": str(error)})
        finally:
            self.loading_text.visible = False
            self.refresh_button.disabled = not self._has_connection
            self._safe_update()

    def _show_message(self, message: str):
        """Показывает сообщение о действии с возможностью модуля."""
        self.set_action_result(message)

    # Специфичные обработчики для модуля health
    async def _on_health_check_specific(self, check_name: str):
        """Выполняет конкретную проверку здоровья."""
        if self.on_health_check_specific:
            try:
                result = await self.on_health_check_specific(check_name)
                self.set_health_result(result.message, error=not result.ok)
            except Exception as e:
                self.set_health_result(f"Ошибка: {e!s}", error=True)

    async def _on_security_report(self):
        """Получает и показывает отчёт безопасности."""
        if self.on_security_report:
            try:
                await self.on_security_report()
            except Exception as e:
                self.set_health_result(f"Ошибка: {e!s}", error=True)

    # Специфичные обработчики для модуля camera
    async def _on_camera_status(self):
        """Получает и показывает статус камеры."""
        if hasattr(self, 'on_camera_status'):
            try:
                await self.on_camera_status()
            except Exception as e:
                self.set_health_result(f"Ошибка: {e!s}", error=True)

    async def _on_camera_events(self):
        """Показывает события камеры."""
        if hasattr(self, 'on_camera_events'):
            try:
                await self.on_camera_events()
            except Exception as e:
                self.set_health_result(f"Ошибка: {e!s}", error=True)

    async def _on_camera_control(self):
        """Открывает управление камерой."""
        if hasattr(self, 'on_camera_control'):
            try:
                await self.on_camera_control()
            except Exception as e:
                self.set_health_result(f"Ошибка: {e!s}", error=True)

    def set_connection_summary(
        self,
        status: str,
        details: str,
        is_configured: bool = False,
        has_connection: bool | None = None,
    ):
        """Обновляет статус подключения и доступность действий."""
        self.connection_details.value = details
        self.status_dot.tooltip = status

        if status == "Подключено":
            self.status_dot.bgcolor = ft.Colors.GREEN_500
        elif status in ("Ошибка подключения", "Не авторизован"):
            self.status_dot.bgcolor = ft.Colors.RED_500
        else:
            self.status_dot.bgcolor = ft.Colors.GREY_400

        # Обновляем доступность действий по факту подключения
        if has_connection is None:
            has_connection = is_configured
        self._has_connection = has_connection
        self.refresh_button.disabled = not has_connection
        if not has_connection:
            # Без подключения запросов к серверу нет — снимаем индикацию загрузки.
            self.loading_text.visible = False
            self.modules_container.controls = [
                ft.Text(
                    (
                        "Укажите адрес сервера в настройках."
                        if not is_configured
                        else "Доступно после подключения к серверу."
                    ),
                    size=14,
                    color=ft.Colors.ON_SURFACE_VARIANT,
                )
            ]
        else:
            self.loading_text.visible = True
            self.loading_text.value = "Загрузка модулей..."
        self._safe_update()

    def _safe_update(self):
        """Обновляет экран, игнорируя ошибку вне активной страницы."""
        try:
            self.update()
        except RuntimeError:
            pass


    def _open_settings(self, e):
        """Открывает экран настроек по нажатию кнопки."""
        self.on_open_settings()

    def _on_camera(self, e):
        """Заглушка: реальная работа с камерой появится на следующих шагах."""
        self.camera_hint.value = "Камера: заглушка, функционал появится на следующих шагах."
        self._safe_update()

    async def _on_health_check(self, e=None):
        """Проверяет здоровье сервера и показывает результат."""
        if self.on_check_health is None:
            self.set_health_result("Проверка пока не подключена.", error=True)
            return

        self.set_health_result("Проверяем здоровье сервера...")

        try:
            result = await self.on_check_health()
        except Exception:
            self.set_health_result("Неожиданная ошибка при проверке.", error=True)
            return
        finally:
            self._safe_update()

        self.set_health_result(result.message, error=not result.ok)

    def set_health_result(self, message: str, *, error: bool = False):
        """Показывает результат проверки здоровья на главном экране."""
        self.set_action_result(message, error=error)

    def set_action_result(self, message: str, *, error: bool = False):
        """Показывает результат действия сервера в карточке подключения."""
        self.action_result_text.value = message
        self.action_result_text.color = ft.Colors.ERROR if error else ft.Colors.ON_SURFACE
        self._safe_update()

