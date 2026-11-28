"""Каркас приложения: основная навигация и служебный экран настроек."""

import flet as ft

from src.core.api_client import ApiClient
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

        self.home_view = HomeView(on_open_settings=self.open_settings)
        self.settings_view = SettingsView(
            initial=self.connection_settings,
            on_save=self._on_settings_saved,
            on_check=self._on_check_connection,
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

        self._checking_connection = False
        self._sync_home_summary()
        if self.connection_settings.api_url:
            self._page.run_task(self._refresh_connection_status)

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
        """Возвращает к основному экрану и обновляет статус подключения."""
        self.current_view = self.current_primary
        self._render()
        if self.current_view == "home" and self.connection_settings.api_url:
            self._page.run_task(self._refresh_connection_status)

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
        """Применяет сохранённые настройки и обновляет статус подключения."""
        self.connection_settings = settings
        if self.settings_store:
            self.settings_store.save(settings)
        self._sync_home_summary()
        if self.connection_settings.api_url:
            self._page.run_task(self._refresh_connection_status)

    async def _on_check_connection(self, settings: ConnectionSettings):
        """Проверяет соединение и отображает результат на главном экране."""
        if self.api_client is None:
            from src.core.api_client import HealthCheckResult
            return HealthCheckResult(False, None, "Клиент API не настроен.")

        result = await self.api_client.check_health(settings)
        if result.ok:
            self.home_view.set_connection_summary(
                status="Подключено",
                details=f"Адрес: {settings.api_url}\n{result.message}",
                is_configured=True,
            )
        else:
            self.home_view.set_connection_summary(
                status="Ошибка подключения",
                details=f"Адрес: {settings.api_url}\n{result.message}",
                is_configured=bool(settings.api_url),
            )
        return result

    def _sync_home_summary(self):
        """Показывает текущий статус подключения на главном экране."""
        settings = self.connection_settings
        if settings.api_url:
            self.home_view.set_connection_summary(
                status="Не подключено",

                details=f"Адрес: {settings.api_url}\nПроверяем подключение...",

                is_configured=True,
            )
        else:
            self.home_view.set_connection_summary(
                status="Не настроено",

                details="Адрес сервера не задан. Откройте настройки для подключения.",

                is_configured=False,
            )

    async def _refresh_connection_status(self):
        """Фоново обновляет статус соединения с сервером."""
        if self._checking_connection or not self.connection_settings.api_url:
            return
        if self.api_client is None:
            return

        self._checking_connection = True
        try:
            self.home_view.set_connection_summary(
                status="Не подключено",

                details=f"Адрес: {self.connection_settings.api_url}\nПроверяем подключение...",

                is_configured=True,
            )
            result = await self.api_client.check_health(self.connection_settings)
            if result.ok:
                self.home_view.set_connection_summary(
                    status="Подключено",

                    details=f"Адрес: {self.connection_settings.api_url}\n{result.message}",

                    is_configured=True,
                )
            else:
                self.home_view.set_connection_summary(
                    status="Ошибка подключения",

                    details=f"Адрес: {self.connection_settings.api_url}\n{result.message}",

                    is_configured=True,
                )
        finally:
            self._checking_connection = False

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