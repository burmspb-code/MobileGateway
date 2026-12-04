"""Главный рабочий экран: статус подключения и динамические модули."""

import flet as ft
from typing import Callable, Any


class HomeView(ft.Column):
    """Главный экран: статус подключения и динамические модули."""

    def __init__(self, on_open_settings, on_check_health, on_refresh_capabilities=None, 
                 on_health_check_specific=None, on_security_report=None,
                 on_camera_status=None, on_camera_events=None, on_camera_control=None):
        """Собирает карточку подключения и динамические модули."""
        super().__init__()
        self.on_open_settings = on_open_settings
        self.on_check_health = on_check_health
        self.on_refresh_capabilities = on_refresh_capabilities
        self.on_health_check_specific = on_health_check_specific
        self.on_security_report = on_security_report
        self.on_camera_status = on_camera_status
        self.on_camera_events = on_camera_events
        self.on_camera_control = on_camera_control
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

        self.connection_details = ft.Text(
            "Адрес сервера не задан. Откройте настройки для подключения.",
            size=14,
            color=ft.Colors.ON_SURFACE_VARIANT,
        )

        # Динамические модули
        self.modules_container = ft.Column(spacing=16)
        self.refresh_button = ft.FilledButton(
            "Обновить модули",
            icon=ft.Icons.REFRESH,
            on_click=self._on_refresh_capabilities,
            style=ft.ButtonStyle(
                shape=ft.RoundedRectangleBorder(radius=10),
                padding=ft.Padding.symmetric(vertical=14),
            ),
        )
        self.loading_text = ft.Text(
            "Загрузка модулей...",
            size=14,
            color=ft.Colors.ON_SURFACE_VARIANT,
        )

        # Изначально показываем загрузку
        self.controls = [
            self._build_connection_card(),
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
                            ft.Text(
                                "Модули",
                                size=18,
                                weight=ft.FontWeight.W_600,
                            ),
                            self.refresh_button,
                            self.loading_text,
                            self.modules_container,
                        ],
                    ),
                ),
            ),
        ]

    def _build_connection_card(self):
        """Строит карточку подключения."""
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
                            controls=[
                                ft.Text(
                                    "Подключение к серверу",
                                    size=18,
                                    weight=ft.FontWeight.W_600,
                                    expand=True,
                                    no_wrap=False,
                                ),
                                self.status_badge,
                            ],
                        ),
                        self.connection_details,
                        ft.FilledButton(
                            "Открыть настройки",
                            icon=ft.Icons.SETTINGS,
                            on_click=self._open_settings,
                            style=ft.ButtonStyle(
                                shape=ft.RoundedRectangleBorder(radius=10),
                                padding=ft.Padding.symmetric(vertical=14),
                            ),
                        ),
                    ],
                ),
            ),
        )

    def set_capabilities(self, capabilities: list, modules_info: dict = None):
        """Обновляет UI на основе полученных возможностей модулей."""
        self.modules_container.controls = []
        
        if not capabilities:
            self.modules_container.controls.append(
                ft.Text(
                    "Нет доступных модулей.",
                    size=14,
                    color=ft.Colors.ON_SURFACE_VARIANT,
                )
            )
        else:
            # Группируем возможности по группам
            groups = {}
            for cap in capabilities:
                group = cap.panel_group or "default"
                if group not in groups:
                    groups[group] = []
                groups[group].append(cap)
            
            # Сортируем группы и возможности внутри групп
            for group_name in sorted(groups.keys()):
                group_caps = sorted(groups[group_name], key=lambda x: x.sort_order)
                
                # Заголовок группы
                if group_name != "default":
                    self.modules_container.controls.append(
                        ft.Text(
                            group_name,
                            size=16,
                            weight=ft.FontWeight.W_600,
                            color=ft.Colors.ON_SURFACE_VARIANT,
                        )
                    )
                
                # Карточки возможностей
                for cap in group_caps:
                    card = self._build_capability_card(cap)
                    self.modules_container.controls.append(card)
        
        if modules_info:
            self.modules_container.controls.append(
                ft.Text(
                    f"Модулей: {modules_info.get('total', 0)} "
                    f"(включено: {modules_info.get('enabled', 0)})",
                    size=12,
                    color=ft.Colors.ON_SURFACE_VARIANT,
                    italic=True,
                )
            )
        
        self.loading_text.visible = False
        self._safe_update()

    def _build_capability_card(self, capability):
        """Строит карточку возможности модуля."""
        # Определяем специфичное поведение для разных типов возможностей
        if capability.key == "health_status":
            button = ft.ElevatedButton(
                "Проверить здоровье",
                on_click=lambda e: self._on_health_check(),
                style=ft.ButtonStyle(
                    shape=ft.RoundedRectangleBorder(radius=10),
                    padding=ft.Padding.symmetric(vertical=12),
                ),
            )
        elif capability.key.startswith("health_check_"):
            check_name = capability.key.replace("health_check_", "")
            button = ft.ElevatedButton(
                f"Проверить {check_name}",
                on_click=lambda e: self._on_health_check_specific(check_name),
                style=ft.ButtonStyle(
                    shape=ft.RoundedRectangleBorder(radius=10),
                    padding=ft.Padding.symmetric(vertical=12),
                ),
            )
        elif capability.key == "security_report":
            button = ft.ElevatedButton(
                "Отчёт безопасности",
                on_click=lambda e: self._on_security_report(),
                style=ft.ButtonStyle(
                    shape=ft.RoundedRectangleBorder(radius=10),
                    padding=ft.Padding.symmetric(vertical=12),
                ),
            )
        elif capability.key == "camera_status":
            button = ft.ElevatedButton(
                "Статус камеры",
                on_click=lambda e: self._on_camera_status(),
                style=ft.ButtonStyle(
                    shape=ft.RoundedRectangleBorder(radius=10),
                    padding=ft.Padding.symmetric(vertical=12),
                ),
            )
        elif capability.key == "camera_events":
            button = ft.ElevatedButton(
                "События камеры",
                on_click=lambda e: self._on_camera_events(),
                style=ft.ButtonStyle(
                    shape=ft.RoundedRectangleBorder(radius=10),
                    padding=ft.Padding.symmetric(vertical=12),
                ),
            )
        elif capability.key == "camera_control":
            button = ft.ElevatedButton(
                "Управление камерой",
                on_click=lambda e: self._on_camera_control(),
                style=ft.ButtonStyle(
                    shape=ft.RoundedRectangleBorder(radius=10),
                    padding=ft.Padding.symmetric(vertical=12),
                ),
            )
        else:
            # Заглушка для неизвестных возможностей
            button = ft.ElevatedButton(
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
        if self.on_refresh_capabilities:
            self.loading_text.visible = True
            self.refresh_button.disabled = True
            self._safe_update()
            # Вызываем колбэк для обновления capabilities
            await self.on_refresh_capabilities()

    def _show_message(self, message: str):
        """Показывает сообщение (заглушка для будущих реализаций)."""
        print(f"Message: {message}")  # В реальном приложении здесь будет диалог или уведомление

    # Специфичные обработчики для модуля health
    async def _on_health_check(self):
        """Выполняет проверку здоровья сервера."""
        if self.on_check_health:
            self.set_health_result("Проверяем здоровье сервера...")
            try:
                result = await self.on_check_health()
                self.set_health_result(result.message, error=not result.ok)
            except Exception as e:
                self.set_health_result(f"Ошибка: {str(e)}", error=True)

    async def _on_health_check_specific(self, check_name: str):
        """Выполняет конкретную проверку здоровья."""
        if self.on_health_check_specific:
            try:
                result = await self.on_health_check_specific(check_name)
                self.set_health_result(result.message, error=not result.ok)
            except Exception as e:
                self.set_health_result(f"Ошибка: {str(e)}", error=True)

    async def _on_security_report(self):
        """Получает и показывает отчёт безопасности."""
        if self.on_security_report:
            try:
                await self.on_security_report()
            except Exception as e:
                self.set_health_result(f"Ошибка: {str(e)}", error=True)

    # Специфичные обработчики для модуля camera
    async def _on_camera_status(self):
        """Получает и показывает статус камеры."""
        if hasattr(self, 'on_camera_status'):
            try:
                await self.on_camera_status()
            except Exception as e:
                self.set_health_result(f"Ошибка: {str(e)}", error=True)

    async def _on_camera_events(self):
        """Показывает события камеры."""
        if hasattr(self, 'on_camera_events'):
            try:
                await self.on_camera_events()
            except Exception as e:
                self.set_health_result(f"Ошибка: {str(e)}", error=True)

    async def _on_camera_control(self):
        """Открывает управление камерой."""
        if hasattr(self, 'on_camera_control'):
            try:
                await self.on_camera_control()
            except Exception as e:
                self.set_health_result(f"Ошибка: {str(e)}", error=True)

    def set_connection_summary(self, status: str, details: str, is_configured: bool = False):
        """Обновляет статус подключения и видимость элементов."""
        self.connection_details.value = details
        self.status_dot.tooltip = status

        if status == "Подключено":
            self.status_dot.bgcolor = ft.Colors.GREEN_500
        elif status in ("Ошибка подключения", "Не авторизован"):
            self.status_dot.bgcolor = ft.Colors.RED_500
        else:
            self.status_dot.bgcolor = ft.Colors.GREY_400

        # Обновляем доступность действий
        self.refresh_button.disabled = not is_configured
        if not is_configured:
            self.loading_text.value = "Укажите адрес сервера в настройках."
            self.modules_container.controls = [
                ft.Text(
                    "Доступно после подключения к серверу.",
                    size=14,
                    color=ft.Colors.ON_SURFACE_VARIANT,
                )
            ]
        else:
            if self.loading_text.value == "Укажите адрес сервера в настройках.":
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

    async def _on_health_check(self, e):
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
        """Показывает результат проверки здоровья (заглушка для будущей реализации)."""
        # В новой реализации результат проверки здоровья может отображаться
        # в динамических модулях, если есть соответствующая возможность
        print(f"Health check result: {message} (error: {error})")
        self._safe_update()

    def set_connection_summary(self, status: str, details: str, is_configured: bool = False):
        """Обновляет статус подключения и видимость элементов."""
        self.connection_details.value = details
        self.status_dot.tooltip = status

        if status == "Подключено":
            self.status_dot.bgcolor = ft.Colors.GREEN_500
        elif status in ("Ошибка подключения", "Не авторизован"):
            self.status_dot.bgcolor = ft.Colors.RED_500
        else:
            self.status_dot.bgcolor = ft.Colors.GREY_400

        # Обновляем видимость модулей и доступность действий
        if not is_configured:
            self.loading_text.value = "Укажите адрес сервера в настройках."
            self.modules_container.controls = [
                ft.Text(
                    "Доступно после подключения к серверу.",
                    size=14,
                    color=ft.Colors.ON_SURFACE_VARIANT,
                )
            ]
        else:
            if self.loading_text.value == "Укажите адрес сервера в настройках.":
                self.loading_text.value = "Загрузка модулей..."
        self._safe_update()

    def _safe_update(self):
        """Обновляет экран, игнорируя ошибку вне активной страницы."""
        try:
            self.update()
        except RuntimeError:
            pass
