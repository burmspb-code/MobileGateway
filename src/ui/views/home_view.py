"""Главный рабочий экран: статус подключения, проверки и камера."""

import flet as ft


class HomeView(ft.Column):
    """Главный экран: статус подключения, тестирование сервера и камера."""

    def __init__(self, on_open_settings, on_check_health):
        """Собирает карточку подключения и два раздела действий."""
        super().__init__()
        self.on_open_settings = on_open_settings
        self.on_check_health = on_check_health
        self.expand = True
        self.spacing = 16
        self.scroll = ft.ScrollMode.AUTO
        # Растягиваем все карточки на всю ширину экрана
        self.horizontal_alignment = ft.CrossAxisAlignment.STRETCH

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

        self.health_check_button = ft.FilledButton(
            "Проверить здоровье",
            icon=ft.Icons.WIFI_FIND,
            on_click=self._on_health_check,
            style=ft.ButtonStyle(
                shape=ft.RoundedRectangleBorder(radius=10),
                padding=ft.Padding.symmetric(vertical=14),
            ),
        )
        self.health_result_text = ft.Text(
            "Проверка здоровья ещё не выполнялась.",
            size=13,
            color=ft.Colors.ON_SURFACE_VARIANT,
        )

        self.testing_card = ft.Card(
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
                        ft.Text("Тестирование сервера", size=18, weight=ft.FontWeight.W_600),
                        self.health_check_button,
                        self.health_result_text,
                    ],
                ),
            ),
        )

        self.camera_button = ft.FilledButton(
            "Камера",
            icon=ft.Icons.PHOTO_CAMERA,
            on_click=self._on_camera,
            style=ft.ButtonStyle(
                shape=ft.RoundedRectangleBorder(radius=10),
                padding=ft.Padding.symmetric(vertical=14),
            ),
        )
        self.camera_hint = ft.Text(
            "",
            size=13,
            color=ft.Colors.ON_SURFACE_VARIANT,
        )

        self.camera_card = ft.Card(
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
                        ft.Text("Камера", size=18, weight=ft.FontWeight.W_600),
                        self.camera_button,
                        self.camera_hint,
                    ],
                ),
            ),
        )

        self.testing_card.visible = True
        self.camera_card.visible = True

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
            ),
            self.testing_card,
            self.camera_card,
        ]


    def _open_settings(self, e):
        """Открывает экран настроек по нажатию кнопки."""
        self.on_open_settings()

    def _on_camera(self, e):
        """Заглушка: реальная работа с камерой появится на следующих шагах."""
        self.camera_hint.value = "Камера: заглушка, функционал появится на следующих шагах."
        self._safe_update()

    async def _on_health_check(self, e):
        """Проверяет здоровье сервера и показывает результат в карточке."""
        if self.on_check_health is None:
            self.set_health_result("Проверка пока не подключена.", error=True)
            return

        self.health_check_button.disabled = True
        self.set_health_result("Проверяем здоровье сервера...")

        try:
            result = await self.on_check_health()
        except Exception:
            self.set_health_result("Неожиданная ошибка при проверке.", error=True)
            return
        finally:
            self.health_check_button.disabled = False
            self._safe_update()

        self.set_health_result(result.message, error=not result.ok)

    def set_health_result(self, message: str, *, error: bool = False):
        """Показывает результат проверки здоровья в карточке тестирования."""
        self.health_result_text.value = message
        self.health_result_text.color = ft.Colors.ERROR if error else ft.Colors.ON_SURFACE
        self._safe_update()

    def set_connection_summary(self, status: str, details: str, is_configured: bool = False):
        """Обновляет статус подключения и видимость карточек действий."""
        self.connection_details.value = details
        self.status_dot.tooltip = status

        if status == "Подключено":
            self.status_dot.bgcolor = ft.Colors.GREEN_500
        elif status in ("Ошибка подключения", "Не авторизован"):
            self.status_dot.bgcolor = ft.Colors.RED_500
        else:
            self.status_dot.bgcolor = ft.Colors.GREY_400

        # Карточки всегда на месте: до подключения только блокируем действия.
        self.testing_card.visible = True
        self.camera_card.visible = True
        self.health_check_button.disabled = not is_configured
        self.camera_button.disabled = not is_configured
        if not is_configured:
            self.health_result_text.value = "Укажите адрес сервера в настройках."
            self.camera_hint.value = "Доступно после подключения к серверу."
        else:
            if self.health_result_text.value == "Укажите адрес сервера в настройках.":
                self.health_result_text.value = "Проверка здоровья ещё не выполнялась."
            if self.camera_hint.value == "Доступно после подключения к серверу.":
                self.camera_hint.value = ""
        self._safe_update()

    def _safe_update(self):
        """Обновляет экран, игнорируя ошибку вне активной страницы."""
        try:
            self.update()
        except RuntimeError:
            pass
