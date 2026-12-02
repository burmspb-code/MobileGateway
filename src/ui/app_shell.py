"""Каркас приложения: основная навигация и служебный экран настроек."""

import flet as ft

from src.core.api_client import ApiClient, HealthCheckResult, LoginResult
from src.core.config import ConnectionSettings
from src.core.settings_store import SettingsStore
from src.ui.views.home_view import HomeView
from src.ui.views.settings_view import SettingsView


class AppShell(ft.Column):
    """Каркас приложения: навигация, шапка и переключение экранов."""

    def __init__(
        self,
        page: ft.Page,
        app_title: str = "Mobile Gateway",
        settings_store: SettingsStore | None = None,
        api_client: ApiClient | None = None,
    ):
        """Создаёт вью, кнопки шапки и восстанавливает настройки подключения."""
        super().__init__()
        self._page = page
        self.app_title = app_title
        self.settings_store = settings_store
        self.api_client = api_client
        self.expand = True
        self.horizontal_alignment = ft.CrossAxisAlignment.STRETCH

        self.current_primary = "home"
        self.current_view = "home"
        self.connection_settings = self.settings_store.load() if self.settings_store else ConnectionSettings()

        self.home_view = HomeView(
            on_open_settings=self.open_settings,
            on_check_health=self._on_check_health,
        )
        self.settings_view = SettingsView(
            initial=self.connection_settings,
            on_save=self._on_settings_saved,
            on_login=self._on_login,
        )

        self.back_button = ft.IconButton(
            icon=ft.Icons.ARROW_BACK,
            tooltip="Назад",
            on_click=self._go_back,
            visible=False,
        )
        self.settings_button = ft.IconButton(
            icon=ft.Icons.SETTINGS,
            tooltip="Настройки",
            on_click=lambda e: self.open_settings(),
        )

        self.title = ft.Text(self.app_title)
        self._page.appbar = ft.AppBar(
            leading=self.back_button,
            title=self.title,
            center_title=False,
            bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
            actions=[self.settings_button],
        )

        self.content_host = ft.Container(
            expand=True,
            padding=16,
            content=self.home_view,
        )
        self.controls = [self.content_host]

        self._validating_session = False
        self._sync_home_summary()
        if self.api_client and self.connection_settings.api_url and self.connection_settings.api_token:
            self._page.run_task(self._validate_session)

    def open_settings(self):
        """Открывает экран настроек."""
        self.current_view = "settings"
        self._render()

    def _go_back(self, e):
        """Возвращает на основной экран, проверяя несохранённые настройки."""
        if self.current_view == "settings" and self.settings_view.has_unsaved_changes():
            self._confirm_leave_settings()
            return
        self._navigate_home()

    def _navigate_home(self):
        """Возвращает к основному экрану."""
        self.current_view = self.current_primary
        self._render()

    def _confirm_leave_settings(self):
        """Показывает диалог подтверждения при несохранённых настройках."""
        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text("Несохранённые изменения"),
            content=ft.Text("Сохранить настройки перед выходом?"),
            actions=[
                ft.TextButton("Не сохранять", on_click=lambda e: self._discard_settings(dialog)),
                ft.TextButton("Отмена", on_click=lambda e: self._cancel_leave(dialog)),
                ft.FilledButton("Сохранить", on_click=lambda e: self._save_and_leave(dialog)),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )
        self._page.show_dialog(dialog)

    def _discard_settings(self, dialog):
        """Отбрасывает изменения и возвращает на основной экран."""
        self.settings_view.revert()
        self._page.pop_dialog()
        self._navigate_home()

    def _cancel_leave(self, dialog):
        """Закрывает диалог подтверждения без действий."""
        self._page.pop_dialog()

    def _save_and_leave(self, dialog):
        """Сохраняет настройки и возвращает на основной экран."""
        if self.settings_view.save_settings():
            self._page.pop_dialog()
            self._navigate_home()
        else:
            self._page.pop_dialog()

    def _on_settings_saved(self, settings: ConnectionSettings):
        """Применяет сохранённые настройки и сбрасывает статус проверки."""
        self.connection_settings = settings
        if self.settings_store:
            self.settings_store.save(settings)
        self._sync_home_summary()

    async def _on_login(self, settings: ConnectionSettings, username: str, password: str):
        """Запрашивает токен доступа у API-приложения mib_server."""
        if self.api_client is None:
            return LoginResult(False, "", 0, "Клиент API не настроен.")
        return await self.api_client.login(settings, username, password)

    async def _validate_session(self):
        """Проверяет токен на сервере при запуске и обновляет статус."""
        if (
            self._validating_session
            or self.api_client is None
            or not self.connection_settings.api_token
        ):
            return

        self._validating_session = True
        try:
            result = await self.api_client.check_token(self.connection_settings)
        finally:
            self._validating_session = False

        details = f"Адрес: {self.connection_settings.api_url}\n{result.message}"
        if result.ok:
            self.home_view.set_connection_summary(
                status="Подключено",
                details=details,
                is_configured=True,
            )
        else:
            self.home_view.set_connection_summary(
                status="Ошибка подключения",
                details=details,
                is_configured=True,
            )
        self.home_view.set_health_result(result.message, error=not result.ok)
        return result

    async def _on_check_health(self):
        """Проверяет здоровье сервера и обновляет статус подключения."""
        if self.api_client is None:
            result = HealthCheckResult(False, None, "Клиент API не настроен.")
        elif self.connection_settings.api_token:
            token_result = await self.api_client.check_token(self.connection_settings)
            result = (
                HealthCheckResult(False, None, token_result.message)
                if not token_result.ok
                else await self.api_client.check_health(self.connection_settings)
            )
        else:
            result = await self.api_client.check_health(self.connection_settings)

        details = f"Адрес: {self.connection_settings.api_url}\n{result.message}"
        if result.ok:
            self.home_view.set_connection_summary(
                status="Подключено",
                details=details,
                is_configured=True,
            )
        else:
            self.home_view.set_connection_summary(
                status="Ошибка подключения",
                details=details,
                is_configured=True,
            )
        return result

    def _sync_home_summary(self):
        """Показывает статус: зелёный при токене, красный без него, серый без адреса."""
        settings = self.connection_settings
        if not settings.api_url:
            self.home_view.set_connection_summary(
                status="Не настроено",
                details="Адрес сервера не задан. Откройте настройки для подключения.",
                is_configured=False,
            )
        elif settings.api_token:
            self.home_view.set_connection_summary(
                status="Подключено",
                details=f"Адрес: {settings.api_url}\nТокен получен, можно работать.",
                is_configured=True,
            )
        else:
            self.home_view.set_connection_summary(
                status="Не авторизован",
                details=(
                    f"Адрес: {settings.api_url}\n"
                    "Токен не получен — откройте настройки и выполните вход."
                ),
                is_configured=True,
            )

    def _render(self):
        """Перерисовывает шапку и содержимое под текущий экран."""
        if self.current_view == "settings":
            self.back_button.visible = True
            self.settings_button.visible = False
            self.title.value = "Настройки"
            self.content_host.content = self.settings_view
        else:
            self.back_button.visible = False
            self.settings_button.visible = True
            self.title.value = self.app_title
            self.content_host.content = self.home_view

        self._page.update()
