"""Каркас приложения: основная навигация и служебный экран настроек."""

import asyncio
import json

import flet as ft

from src.core import storage_paths
from src.core.api_client import (
    ApiClient,
    HealthCheckResult,
    LoginResult,
    _format_health_check_result,
)
from src.core.app_log import LOGGER, safe_url
from src.core.app_settings import AppSettings
from src.core.channel_store import ChannelRecord
from src.core.clipboard import Clipboard
from src.core.codec_probe import CodecProbe
from src.core.config import ConnectionSettings
from src.core.identity import IdentityClient
from src.core.installed_modules import InstalledModulesStore
from src.core.push_channel import (
    EnvelopeError,
    PushChannelEnvelope,
    link_from_route,
    looks_like_link,
    parse_envelope,
    parse_link,
)
from src.core.push_channels import ChannelConfirmError, ChannelService
from src.core.qr_scanner import QrDetectedEvent, QrScanner
from src.core.settings_store import SettingsStore
from src.ui.styles import APP_BG
from src.ui.views.camera_view import CameraView
from src.ui.views.health_view import HealthView
from src.ui.views.home_view import HomeView
from src.ui.views.settings_view import SettingsView

MODULE_KINDS = {
    CameraView.MODULE_ID: CameraView.STORAGE_KINDS,
    HealthView.MODULE_ID: HealthView.STORAGE_KINDS,
}
"""Типы папок, объявленные локальными модулями."""


class AppShell(ft.Column):
    """Каркас приложения: навигация, шапка и переключение экранов."""

    def __init__(
        self,
        page: ft.Page,
        app_title: str = "Mobile Gateway",
        settings_store: SettingsStore | None = None,
        api_client: ApiClient | None = None,
        channel_service: ChannelService | None = None,
        app_settings: AppSettings | None = None,
        identity_client: IdentityClient | None = None,
        clipboard: Clipboard | None = None,
        codec_probe: CodecProbe | None = None,
    ):
        """Создаёт вью, кнопки шапки и восстанавливает настройки подключения."""
        super().__init__()
        self._page = page
        self.app_title = app_title
        self.settings_store = settings_store
        self.api_client = api_client
        self.channel_service = channel_service
        self.identity_client = identity_client
        self.clipboard = clipboard
        self._qr_dialog: ft.AlertDialog | None = None
        self._qr_scanner: QrScanner | None = None
        self._qr_handled = False
        self._confirm_dialog: ft.AlertDialog | None = None
        self._confirm_action = None
        self._message_read_view: ft.Control | None = None
        self._message_view_return: ft.Control | None = None
        self._app_visible = True
        self._notification_permission_granted = True
        self._notification_banner: ft.Container | None = None
        self.file_picker = ft.FilePicker()
        self._page.services.append(self.file_picker)
        self.expand = True
        self.horizontal_alignment = ft.CrossAxisAlignment.STRETCH

        self.current_primary = "home"
        self.current_view = "home"
        self.connection_settings = self.settings_store.load() if self.settings_store else ConnectionSettings()
        LOGGER.debug(
            "settings_loaded",
            configured=bool(self.connection_settings.api_url),
            has_token=bool(self.connection_settings.api_token),
            save_session=self.connection_settings.save_session,
        )
        if app_settings is None:
            self.app_settings = AppSettings()
            self._page.services.append(self.app_settings)
        else:
            self.app_settings = app_settings
        if codec_probe is None:
            self.codec_probe = CodecProbe()
            self._page.services.append(self.codec_probe)
        else:
            self.codec_probe = codec_probe
        self.installed_modules = InstalledModulesStore(page)
        self._module_payload: dict | None = None
        self._settings_modules_payload: dict | None = None
        self._catalog_lock = asyncio.Lock()
        self._catalog_payload: dict | None = None
        self._catalog_error: str | None = None
        self._catalog_loaded = False
        restored = []
        for name in self.installed_modules.installed():
            kinds = MODULE_KINDS.get(name)
            if kinds is not None:
                storage_paths.register(name, kinds)
                restored.append(name)
        LOGGER.debug("modules_restored", modules=restored)

        self.home_view = HomeView(
            on_open_settings=self.open_settings,
            on_check_health=self._on_check_health,
            on_refresh_capabilities=self._refresh_capabilities,
            on_health_check_specific=self._on_health_check_specific,
            on_security_report=self._on_security_report,
            on_camera_status=self._on_camera_status,
            on_camera_events=self._on_camera_events,
            on_camera_control=self._on_camera_control,
            on_open_module=self.open_module,
            on_connect_module=self.connect_module,
            on_push_connect=self.open_qr_scanner,
            on_push_connect_link=self._connect_from_link,
            on_push_select_channel=self._select_push_channel,
            on_push_disconnect=self._disconnect_push_channel,
            on_push_open_message=self._open_fullscreen_message,
            on_push_delete_messages=self._delete_messages,
            on_push_clear_topic=self._clear_topic_history,
        )
        self.home_view.set_installed_modules(self.installed_modules.installed())
        self.home_view.set_supported_modules(MODULE_KINDS.keys())
        self.camera_view = CameraView(
            on_status=self._camera_status_data,
            on_events=self._camera_events_data,
            on_control=self._camera_control_data,
            on_live=self._camera_live_data,
            on_snapshot=self._camera_snapshot_url,
            on_clip=self._camera_clip_url,
            on_save_snapshot=self._camera_snapshot_bytes,
            on_save_clip=self._camera_clip_bytes,
            file_picker=self.file_picker,
        )
        self.health_view = HealthView(
            on_checks=self._health_checks_data,
            on_check=self._health_check_data,
            on_security=self._health_security_data,
        )
        self.settings_view = SettingsView(
            initial=self.connection_settings,
            on_save=self._on_settings_saved,
            on_login=self._on_login,
            on_refresh_modules=self._refresh_modules_info,
            on_clear_credentials=self.clear_credentials,
            on_delete_storage=self.delete_storage,
            on_show_logs=self.show_logs,
            on_copy_device_id=self._copy_device_id,
        )
        self.settings_view.set_installed_modules(self.installed_modules.installed())

        self.back_button = ft.IconButton(
            icon=ft.Icons.ARROW_BACK,
            tooltip="Назад",
            on_click=self._go_back,
            visible=False,
        )
        self.title = ft.Text(self.app_title)
        self._page.appbar = ft.AppBar(
            leading=self.back_button,
            title=ft.Row(
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Image(
                        src="icon.png",
                        width=28,
                        height=28,
                        border_radius=6,
                        fit=ft.BoxFit.COVER,
                    ),
                    self.title,
                ],
            ),
            center_title=False,
            bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
        )

        self.content_host = ft.Container(
            expand=True,
            padding=16,
            bgcolor=APP_BG,
            content=self.home_view,
        )
        self.controls = [self.content_host]
        self._notification_banner = ft.Container(
            visible=False,
            padding=12,
            bgcolor=ft.Colors.ERROR_CONTAINER,
            border_radius=8,
            content=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Text(
                        "Уведомления отключены в настройках Android: "
                        "баннеры и пуши не показываются.",
                        size=12,
                        expand=True,
                    ),
                    ft.TextButton(
                        "Включить",
                        on_click=lambda e: self._page.run_task(
                            self._open_notification_settings
                        ),
                    ),
                ],
            ),
        )
        self.controls.insert(0, self._notification_banner)

        self._validating_session = False
        self._refreshing_capabilities = False
        self._refreshing_modules_info = False
        self._sync_home_summary()
        if app_settings is None and storage_paths.using_system_directory():
            self._show_storage_permission_dialog()

        # При инициализации обновляем состояние кнопки обновления модулей
        has_connection = self._has_connection()
        self.settings_view.update_connection_state(has_connection)
        
        if self.app_settings is not None:
            self._page.run_task(self._sync_foreground_service)

    async def _log_notification_diagnostics(self) -> None:
        """Пишет в лог важность каналов и состояние DND на текущий момент."""
        if self.app_settings is None:
            return
        try:
            diagnostics = await self.app_settings.notification_diagnostics()
            if diagnostics:
                LOGGER.debug(
                    "notification_channel_diagnostics",
                    **{str(key): value for key, value in diagnostics.items()},
                )
        except Exception as error:
            LOGGER.debug("notification_diagnostics_failed", error=str(error))

        if self.api_client and self.connection_settings.api_url and self.connection_settings.api_token:
            # Загрузку модулей планирует update_connection_status() — не дублируем её здесь.
            self._page.run_task(self._validate_session)

    async def _sync_foreground_service(self) -> None:
        """Держит FGS включённым при разрешённых уведомлениях и показывает плашку при отказе."""
        if self.app_settings is None:
            return
        try:
            granted = await self.app_settings.has_notification_permission()
            granted = granted is not False
            if granted != self._notification_permission_granted:
                self._notification_permission_granted = granted
                LOGGER.debug("notification_permission_state", granted=granted)
            if self._notification_banner is not None:
                self._notification_banner.visible = not granted
                try:
                    await self._notification_banner.update_async()
                except Exception:
                    pass
            if granted:
                await self.app_settings.start_foreground()
                LOGGER.log("background_notifications_service_started")
            else:
                await self.app_settings.stop_foreground()
                LOGGER.log("background_notifications_permission_denied")
            await self._log_notification_diagnostics()
        except Exception as error:
            LOGGER.log(
                "background_notifications_start_failed",
                level="ERROR",
                error=str(error),
            )

    async def _open_notification_settings(self, e=None) -> None:
        """Открывает системные настройки уведомлений приложения."""
        if self.app_settings is None:
            return
        try:
            await self.app_settings.open_notification_settings()
            LOGGER.log("notification_settings_opened")
        except Exception as error:
            LOGGER.log(
                "notification_settings_open_failed",
                level="ERROR",
                error=str(error),
            )

    def _has_connection(self) -> bool:
        """Возвращает True, если есть адрес, токен и настроенный API-клиент."""
        return bool(
            self.connection_settings.api_url
            and self.connection_settings.api_token
            and self.api_client is not None
        )

    def open_settings(self):
        """Открывает экран настроек и обновляет информацию о модулях."""
        self.current_view = "settings"
        self._render()

        # Обновляем состояние кнопки обновления модулей после перехода на экран
        self.settings_view.update_connection_state(self._has_connection())
        self._sync_destructive_buttons()
        self._refresh_identity_view()
        if self._has_connection() and not self._refreshing_modules_info:
            self._page.run_task(self._refresh_modules_info)

    def _show_dialog(self, dialog: ft.AlertDialog):
        """Показывает один диалог, предварительно закрыв предыдущий."""
        self._hide_dialog()
        self._active_dialog = dialog
        self._page.show_dialog(dialog)

    def _hide_dialog(self):
        """Закрывает текущий диалог, если он открыт."""
        if getattr(self, "_active_dialog", None) is not None or getattr(self._page, "dialog", None) is not None:
            try:
                self._page.pop_dialog()
            except Exception:
                pass
            self._active_dialog = None

    def _show_storage_permission_dialog(self):
        """Объясняет пользователю, зачем приложению доступ к файлам."""
        dialog = ft.AlertDialog(
            title=ft.Text("Доступ к файлам"),
            content=ft.Text(
                "Доступ к файлам не выдан. Папка MobileGateway будет размещена "
                f"в системной папке приложения: {storage_paths.selected_directory()}. "
                "На Android 9 она видна через файл-менеджер в разделе Android → data. "
                "Чтобы хранить файлы в корне накопителя, выдайте разрешение и "
                "удалите папку приложения в настройках."
            ),
            actions=[
                ft.TextButton("Открыть настройки", on_click=self._open_storage_settings),
            ],
        )
        self._storage_dialog = dialog
        self._show_dialog(dialog)

    def _close_storage_dialog(self, e=None):
        """Закрывает диалог объяснения доступа к файлам."""
        self._hide_dialog()
        self._storage_dialog = None

    async def _open_storage_settings(self, e=None):
        """Открывает настройки разрешений приложения."""
        self._close_storage_dialog()
        await self.request_storage()

    async def show_logs(self):
        """Открывает окно с содержимым служебного лога."""
        text = LOGGER.content() or "Логи пока пусты."
        content = ft.Column(
            scroll=ft.ScrollMode.ALWAYS,
            height=360,
            controls=[ft.Text(text, size=11, selectable=True)],
        )
        dialog = ft.AlertDialog(
            title=ft.Text("Служебные логи"),
            content=content,
            actions=[ft.TextButton("Закрыть", on_click=self._close_logs_dialog)],
        )
        self._logs_dialog = dialog
        self._show_dialog(dialog)

    def _close_logs_dialog(self, e=None):
        """Закрывает диалог просмотра логов."""
        self._hide_dialog()
        self._logs_dialog = None

    def _identity_status(self, text: str) -> None:
        """Показывает результат операции с удостоверением в настройках."""
        self.settings_view.set_identity_status(text)
        LOGGER.log("identity_ui", detail=text)

    def _refresh_identity_view(self) -> None:
        """Обновляет показанный ID устройства из identity-клиента."""
        if self.identity_client is not None:
            self.settings_view.set_device_id(self.identity_client.device_id)

    async def _copy_device_id(self, device_id: str) -> bool:
        """Копирует ID устройства в системный буфер; возвращает True при успехе."""
        if self.clipboard is None:
            self._identity_status("Сервис буфера обмена не настроен")
            return False
        try:
            await self.clipboard.copy(device_id)
        except Exception as error:
            LOGGER.log("clipboard_copy_failed", level="ERROR", error=str(error))
            self._identity_status("Не удалось скопировать ID устройства")
            return False
        return True

    async def request_storage(self):
        """Открывает настройки разрешений приложения через нативный сервис."""
        try:
            await self.app_settings.open_app_details()
        except Exception as error:
            LOGGER.log("settings_open_failed", level="ERROR", error=str(error))
            self.home_view.set_action_result(
                "Не удалось открыть настройки. Найдите приложение "
                "MobileGateway в Настройках → Приложениях и разрешите доступ к файлам."
            )

    def _sync_destructive_buttons(self):
        """Блокирует кнопки удаления, если удалять уже нечего."""
        credentials_present = bool(
            self.connection_settings.api_url or self.connection_settings.api_token
        )
        self.settings_view.update_destructive_buttons(
            credentials_present=credentials_present,
            folder_present=storage_paths.app_folder_exists(),
        )

    def _confirm_destructive(self, title: str, text: str, action):
        """Показывает диалог подтверждения перед удалением."""
        self._confirm_action = action
        dialog = ft.AlertDialog(
            title=ft.Text(title),
            content=ft.Text(text),
            actions=[
                ft.TextButton("Отмена", on_click=self._close_confirm_dialog),
                ft.TextButton("Удалить", on_click=self._accept_destructive),
            ],
        )
        self._confirm_dialog = dialog
        self._show_dialog(dialog)

    def _close_confirm_dialog(self, e=None):
        """Закрывает диалог подтверждения без удаления."""
        self._hide_dialog()
        self._confirm_dialog = None
        self._confirm_action = None

    async def _accept_destructive(self, e=None):
        """Закрывает диалог и выполняет подтверждённое удаление."""
        action = self._confirm_action
        self._close_confirm_dialog()
        if action is not None:
            await action()

    async def clear_credentials(self):
        """Запрашивает подтверждение и удаляет сохранённые учётные данные."""
        self._confirm_destructive(
            "Удалить учётные данные?",
            "Текущий сервер будет отключен. Будут удалены адрес сервера, "
            "логин и токен, а также список подключённых модулей и push-подписки. "
            "Пароль на устройстве не хранится.",
            self._do_clear_credentials,
        )

    async def _do_clear_credentials(self):
        """Отключает текущий сервер: данные, модули и push-подписки."""
        if self.channel_service is not None:
            for channel in self.channel_service.store.channels():
                try:
                    await self.channel_service.disconnect(channel.topic)
                except Exception as error:
                    LOGGER.log(
                        "push_unsubscribe_failed", level="ERROR", error=str(error)
                    )
        if self.settings_store is not None:
            self.settings_store.clear()
        self.connection_settings = ConnectionSettings(save_session=False)
        self._invalidate_catalog()
        self.installed_modules.clear()
        storage_paths.reset()
        self.settings_view.reset_credentials()
        self.settings_view.set_installed_modules(())
        self.home_view.set_installed_modules(())
        self.home_view.notifications_view.set_channels([])
        self._module_payload = None
        self._settings_modules_payload = None
        self.home_view.set_capabilities([])
        self._sync_home_summary()
        LOGGER.log("credentials_cleared")
        LOGGER.debug("server_disconnected", modules=True, push=True)
        self._sync_destructive_buttons()

    async def delete_storage(self):
        """Запрашивает подтверждение и удаляет папку приложения."""
        self._confirm_destructive(
            "Удалить папку приложения?",
            "Будут удалены фото, видео, логи и события модулей. "
            "Папка MobileGateway будет пересоздана при повторном запуске приложения.",
            self._do_delete_storage,
        )

    async def _do_delete_storage(self):
        """Удаляет папку приложения со всеми файлами модулей."""
        LOGGER.log("storage_delete_requested")
        LOGGER.debug("delete_directory_started")
        _, deleted, errors = storage_paths.delete_app_folder()
        self._settings_modules_payload = None
        self.settings_view.set_modules_info(
            {"total": 0, "present": 0, "enabled": 0, "modules": []}
        )
        if errors:
            message = (
                f"Удалено файлов: {deleted}. Не удалось удалить элементов: {errors}. "
                "Проверьте разрешение приложения на доступ к файлам."
            )
        else:
            message = "Папка MobileGateway удалена."
        self._sync_destructive_buttons()
        self.home_view.set_action_result(message)

    def connect_module(self, name: str):
        """Подключает модуль по выбору пользователя и создаёт его папки."""
        kinds = MODULE_KINDS.get(name)
        if kinds is None:
            return
        self.installed_modules.add(name)
        storage_paths.register(name, kinds)
        LOGGER.log("module_connected", module=name)
        self.home_view.set_installed_modules(self.installed_modules.installed())
        self.settings_view.set_installed_modules(self.installed_modules.installed())
        if self._settings_modules_payload is not None:
            self.settings_view.set_modules_info(self._settings_modules_payload)
        if self._module_payload is not None:
            self.home_view.set_capabilities([], self._module_payload)

    def open_module(self, name: str):
        """Открывает рабочее окно модуля по его имени."""
        if name not in MODULE_KINDS or name not in self.installed_modules.installed():
            return
        self.current_view = f"module:{name}"
        self._render()
        if name == "camera":
            self._page.run_task(self.camera_view.refresh_indicator)

    def _go_back(self, e):
        """Возвращает на основной экран, проверяя несохранённые настройки."""
        if self.current_view == "settings" and self.settings_view.has_unsaved_changes():
            self._confirm_leave_settings()
            return
        self._navigate_home()

    async def handle_system_back(self, e) -> None:
        """Обрабатывает аппаратную кнопку «Назад»: возврат домой или сворачивание в фон."""
        if self.home_view.notifications_view.cancel_selection():
            await self._confirm_pop(False)
            return
        if self._message_read_view is not None:
            self._close_fullscreen_message()
            await self._confirm_pop(False)
            return
        if getattr(self, "_active_dialog", None) is not None or getattr(self._page, "dialog", None) is not None:
            self._close_active_dialog()
            await self._confirm_pop(False)
            return
        if self.current_view != self.current_primary:
            self._go_back(e)
        else:
            await self._background_app()
        await self._confirm_pop(False)

    async def _confirm_pop(self, should_pop: bool) -> None:
        """Отвечает Flet на запрос системного возврата назад."""
        views = getattr(self._page, "views", None)
        if views:
            await views[0].confirm_pop(should_pop)

    def _close_active_dialog(self) -> None:
        """Закрывает открытый диалог и освобождает занятые им ресурсы."""
        if self._qr_dialog is not None:
            self._close_qr_scanner()
        elif self._confirm_dialog is not None:
            self._close_confirm_dialog()
        elif getattr(self, "_logs_dialog", None) is not None:
            self._close_logs_dialog()
        elif getattr(self, "_storage_dialog", None) is not None:
            self._close_storage_dialog()
        else:
            self._hide_dialog()

    async def _background_app(self, e=None) -> None:
        """Сворачивает приложение в фон через нативный сервис Android."""
        if self.app_settings is not None:
            await self.app_settings.background_app()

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
        self._show_dialog(dialog)

    def _discard_settings(self, dialog):
        """Отбрасывает изменения и возвращает на основной экран."""
        self.settings_view.revert()
        self._hide_dialog()
        self._navigate_home()

    def _cancel_leave(self, dialog):
        """Закрывает диалог подтверждения без действий."""
        self._hide_dialog()

    def _save_and_leave(self, dialog):
        """Сохраняет настройки и возвращает на основной экран."""
        saved = self.settings_view.save_settings()
        self._hide_dialog()
        if saved:
            self._navigate_home()

    def _on_settings_saved(self, settings: ConnectionSettings):
        """Применяет сохранённые настройки и сбрасывает статус проверки."""
        self.connection_settings = settings
        self._invalidate_catalog()
        if self.settings_store:
            self.settings_store.save(settings)
        LOGGER.debug(
            "settings_saved",
            api_url=settings.api_url,
            username=settings.username,
            timeout=settings.timeout,
            save_session=settings.save_session,
        )
        self._sync_home_summary()
        
        # Обновляем состояние кнопки обновления модулей
        has_connection = self._has_connection()
        self.settings_view.update_connection_state(has_connection)
        self._sync_destructive_buttons()

        # Если есть подключение, обновляем capabilities и информацию о модулях
        if has_connection:
            self._page.run_task(self._refresh_capabilities)
            self._page.run_task(self._refresh_modules_info)

    async def _on_login(self, settings: ConnectionSettings, username: str, password: str):
        """Запрашивает токен доступа у API-приложения mib_server."""
        if self.api_client is None:
            LOGGER.debug("login_failed", reason="api_client_missing")
            return LoginResult(False, "", 0, "Клиент API не настроен.")
        result = await self.api_client.login(settings, username, password)
        LOGGER.debug("login_finished", ok=result.ok, message=result.message)
        return result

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

        LOGGER.debug("session_checked", ok=result.ok, message=result.message)
        details = f"Адрес: {self.connection_settings.api_url}\n{result.message}"
        if result.ok:
            self.update_connection_status(
                status="Подключено",
                details=details,
                is_configured=True,
            )
        else:
            self.update_connection_status(
                status="Ошибка подключения",
                details=details,
                is_configured=True,
            )
        # Сообщение уже выведено в карточке подключения — не дублируем его в строке действия.
        self.home_view.set_action_result("")
        return result

    def update_connection_status(self, status: str, details: str, is_configured: bool = False):
        """Обновляет статус подключения во всех компонентах."""
        has_connection = self._has_connection()
        self.home_view.set_connection_summary(
            status, details, is_configured, has_connection=has_connection
        )

        # Обновляем состояние кнопки обновления модулей в настройках
        self.settings_view.update_connection_state(has_connection)

        if has_connection:
            # При успешном подключении обновляем capabilities
            self._page.run_task(self._refresh_capabilities)
            # И обновляем информацию о модулях в настройках
            self._page.run_task(self._refresh_modules_info)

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

        # Подробный результат показывается в строке действия, здесь только адрес и итог.
        details = (
            f"Адрес: {self.connection_settings.api_url}\n"
            f"Проверка здоровья: {'успешно' if result.ok else 'с ошибкой'}."
        )
        if result.ok:
            self.update_connection_status(
                status="Подключено",
                details=details,
                is_configured=True,
            )
        else:
            self.update_connection_status(
                status="Ошибка подключения",
                details=details,
                is_configured=True,
            )
        return result

    def _sync_home_summary(self):
        """Показывает статус: зелёный при токене, красный без него, серый без адреса."""
        settings = self.connection_settings
        if not settings.api_url:
            self.update_connection_status(
                status="Не настроено",
                details="Адрес сервера не задан. Откройте настройки для подключения.",
                is_configured=False,
            )
        elif settings.api_token:
            self.update_connection_status(
                status="Подключено",
                details=f"Адрес: {settings.api_url}\nТокен получен, можно работать.",
                is_configured=True,
            )
        else:
            self.update_connection_status(
                status="Не авторизован",
                details=(
                    f"Адрес: {settings.api_url}\n"
                    "Токен не получен — откройте настройки и выполните вход."
                ),
                is_configured=True,
            )

    def _render(self):
        """Перерисовывает шапку и содержимое под текущий экран."""
        if self.current_view != "module:camera":
            self.camera_view.stop_live()
        if self.current_view == "settings":
            self.back_button.visible = True
            self.title.value = "Настройки"
            self.content_host.content = self.settings_view
        elif self.current_view == "module:camera":
            self.back_button.visible = True
            self.title.value = "Камера"
            self.content_host.content = self.camera_view
        elif self.current_view == "module:health":
            self.back_button.visible = True
            self.title.value = "Здоровье сервера"
            self.content_host.content = self.health_view
        else:
            self.back_button.visible = False
            self.title.value = self.app_title
            self.content_host.content = self.home_view

        self._page.update()

    async def _load_catalog(self, force: bool = False) -> dict:
        """Загружает каталог модулей один раз и кэширует результат."""
        async with self._catalog_lock:
            if self._catalog_loaded and not force:
                if self._catalog_error is not None:
                    raise RuntimeError(self._catalog_error)
                return self._catalog_payload or {}
            self._catalog_error = None
            try:
                info = await self.api_client.get_modules_info(self.connection_settings)
                self._catalog_payload = {
                    "total": info.total,
                    "present": info.present,
                    "enabled": info.enabled,
                    "modules": [
                        {
                            "name": module.name,
                            "title": module.title,
                            "description": module.description,
                            "client_description": module.client_description,
                            "prefix": module.prefix,
                            "version": module.version,
                            "enabled": module.enabled,
                            "present": module.present,
                            "instructions": module.instructions,
                            "endpoints_count": module.endpoints_count,
                            "panels_count": module.panels_count,
                        }
                        for module in info.modules
                    ],
                }
                LOGGER.debug(
                    "module_catalog_loaded",
                    total=info.total,
                    present=info.present,
                    enabled=info.enabled,
                    modules=[module.name for module in info.modules],
                )
            except Exception as error:
                self._catalog_error = str(error)
                LOGGER.debug("module_catalog_load_failed", error=str(error))
                raise
            finally:
                self._catalog_loaded = True
            return self._catalog_payload or {}

    def _invalidate_catalog(self) -> None:
        """Сбрасывает кэш каталога после изменения подключения."""
        self._catalog_loaded = False
        self._catalog_payload = None
        self._catalog_error = None

    async def _refresh_capabilities(self, force: bool = False):
        """Обновляет главный экран из общего каталога модулей."""
        if self.api_client is None or not self.connection_settings.api_token:
            self.home_view.loading_text.visible = False
            self.home_view._safe_update()
            return
        if self._refreshing_capabilities:
            return

        self._refreshing_capabilities = True
        try:
            self.home_view.set_capabilities([])
            try:
                payload = await self._load_catalog(force=force)
            except Exception as error:
                LOGGER.debug("capabilities_refresh_failed", error=str(error))
                self.home_view.set_capabilities([], {"error": str(error)})
                return
            self._module_payload = payload
            self.home_view.set_installed_modules(self.installed_modules.installed())
            self.home_view.set_capabilities([], payload)
        finally:
            self._refreshing_capabilities = False

    async def _on_health_check_specific(self, check_name: str) -> HealthCheckResult:
        """Выполняет конкретную проверку здоровья и возвращает результат для UI."""
        try:
            result = await self.api_client.run_health_check(self.connection_settings, check_name)
            message = _format_health_check_result(check_name, result)
            return HealthCheckResult(result.ok, None, message)
        except Exception as error:
            return HealthCheckResult(
                False, None, f"Ошибка при проверке '{check_name}': {error}"
            )

    async def _on_security_report(self):
        """Получает и показывает отчёт безопасности."""
        try:
            report = await self.api_client.get_security_report(self.connection_settings)
            # В реальном приложении здесь будет красивый вывод отчёта
            self._show_message(f"Отчёт безопасности получен. Статус: {report.get('status', 'unknown')}")
        except Exception as e:
            self._show_message(f"Ошибка при получении отчёта безопасности: {e!s}", error=True)

    async def _health_checks_data(self) -> list:
        """Возвращает список настроенных проверок сервера."""
        return await self.api_client.get_health_checks(self.connection_settings)

    async def _health_check_data(self, name: str):
        """Выполняет одну проверку и возвращает форматированный результат."""
        result = await self.api_client.run_health_check(self.connection_settings, name)
        message = _format_health_check_result(name, result)
        return HealthCheckResult(result.ok, None, message)

    async def _health_security_data(self) -> dict:
        """Возвращает отчёт о безопасности сервера."""
        return await self.api_client.get_security_report(self.connection_settings)

    async def _camera_status_data(self) -> dict:
        """Возвращает статус камеры с сервера."""
        return await self.api_client.get_camera_status(self.connection_settings)

    async def _camera_events_data(self, limit: int = 20) -> list:
        """Возвращает последние события камеры с сервера."""
        return await self.api_client.get_camera_events(
            self.connection_settings, limit=limit
        )

    async def _camera_control_data(self, profile: str) -> dict:
        """Устанавливает профиль камеры и возвращает ответ сервера."""
        return await self.api_client.control_camera(self.connection_settings, profile)

    def _media_base_url(self) -> str:
        """Возвращает базовый адрес сервера без пути API для медиа."""
        return self.connection_settings.normalized().api_url.rstrip("/")

    async def _camera_live_data(self, quality: str = "main") -> dict:
        """Получает hls-токен, бронирует поток и возвращает URL его плейлиста."""
        if quality not in ("main", "sub"):
            raise ValueError("Неизвестное качество live-потока.")
        LOGGER.debug("camera_live_start", quality=quality)
        support = await self.codec_probe.supported()
        LOGGER.debug(
            "camera_live_codec_probe",
            quality=quality,
            avc=support["avc"],
            hevc=support["hevc"],
            hwdec="no",
        )
        token_data = await self.api_client.get_camera_live_token(
            self.connection_settings
        )
        token = token_data.get("token", "")
        if not token:
            LOGGER.log("camera_live_token_missing", level="ERROR", quality=quality)
            raise ValueError("Сервер не вернул HLS-токен.")
        LOGGER.debug(
            "camera_live_token",
            quality=quality,
            url=safe_url(token_data.get("url", "")),
            expires_in=token_data.get("expires_in"),
        )

        info = await self.api_client.get_camera_live_info(
            self.connection_settings, token, quality=quality
        )
        playlist_url = info.get("playlist_url", "")
        if not playlist_url:
            LOGGER.log("camera_live_playlist_missing", level="ERROR", quality=quality)
            raise ValueError("Сервер не вернул адрес live-плейлиста.")
        LOGGER.debug(
            "camera_live_info",
            quality=quality,
            codec=info.get("codec", ""),
            bitrate_bps=info.get("bitrate_bps", 0),
            width=info.get("width"),
            height=info.get("height"),
            expires_in=info.get("expires_in"),
            url=safe_url(playlist_url),
        )

        return {
            "url": self._media_url(playlist_url),
            "expires_in": int(info.get("expires_in") or token_data.get("expires_in", 300)),
            "quality": info.get("quality", quality),
            "playlist": "",
            "codec": info.get("codec", ""),
            "hwdec": "no",
            "bitrate_bps": info.get("bitrate_bps", 0),
            "width": info.get("width"),
            "height": info.get("height"),
        }

    def _media_url(self, url: str) -> str:
        """Превращает относительный URL медиа в абсолютный."""
        if not url:
            raise ValueError("Сервер не вернул адрес медиа.")
        if url.startswith("http://") or url.startswith("https://"):
            return url
        return f"{self._media_base_url()}{url}"

    async def _camera_snapshot_url(self, event: dict) -> str:
        """Возвращает абсолютный адрес снимка события."""
        return self._media_url(event.get("snapshot_url", ""))

    async def _camera_clip_url(self, event: dict) -> str:
        """Возвращает абсолютный адрес клипа события."""
        return self._media_url(event.get("clip_url", ""))

    async def _camera_snapshot_bytes(self, event: dict) -> bytes:
        """Скачивает байты снимка по URL события с media-токеном."""
        url = event.get("snapshot_url", "")
        if url:
            return await self.api_client.get_camera_media(
                self.connection_settings, self._media_url(url)
            )
        return await self.api_client.get_camera_snapshot(
            self.connection_settings, str(event.get("id", ""))
        )

    async def _camera_clip_bytes(self, event: dict) -> bytes:
        """Скачивает байты клипа по URL события с media-токеном."""
        url = event.get("clip_url", "")
        if url:
            return await self.api_client.get_camera_media(
                self.connection_settings, self._media_url(url)
            )
        return await self.api_client.get_camera_clip(
            self.connection_settings, str(event.get("id", ""))
        )

    async def _on_camera_status(self):
        """Показывает краткий статус камеры на главном экране."""
        try:
            status = await self._camera_status_data()
            message = f"Статус камеры: {status.get('profile', 'unknown')}"
            if status.get('camera_online'):
                message += f", онлайн, FPS: {status.get('camera_fps', 0)}"
            else:
                message += ", оффлайн"
            self._show_message(message)
        except Exception as e:
            self._show_message(f"Ошибка при получении статуса камеры: {e!s}", error=True)

    async def _on_camera_events(self):
        """Показывает краткий список событий на главном экране."""
        try:
            events = await self._camera_events_data(10)
            if not events:
                self._show_message("Нет событий камеры")
                return
            message = f"Найдено {len(events)} событий:\n"
            for event in events[:5]:
                message += (
                    f"- {event.get('time', 0):.0f}: {event.get('label', 'unknown')} "
                    f"({event.get('score', 0):.2f})\n"
                )
            self._show_message(message)
        except Exception as e:
            self._show_message(f"Ошибка при получении событий камеры: {e!s}", error=True)

    async def _on_camera_control(self):
        """Перенаправляет к управлению профилем в окне камеры."""
        self._show_message("Откройте «Работа с камерой» для управления профилем.")

    async def _on_module_toggle(self, module_name: str, enable: bool):
        """Переключает состояние модуля (включение/отключение)."""
        if self.api_client is None or not self.connection_settings.api_token:
            return

        try:
            if enable:
                await self.api_client.enable_module(self.connection_settings, module_name)
            else:
                await self.api_client.disable_module(self.connection_settings, module_name)

            # Обновляем capabilities
            await self._refresh_capabilities()
            
            # Показываем сообщение о результате
            message = f"Модуль '{module_name}' {'включен' if enable else 'отключен'}. Применится после рестарта сервера."
            self._show_message(message)
        except Exception as e:
            error_message = f"Ошибка при переключении модуля '{module_name}': {e!s}"
            self._show_message(error_message, error=True)

    def _show_message(self, message: str, error: bool = False):
        """Показывает сообщение пользователю на главном экране."""
        self.home_view.set_action_result(message, error=error)

    def handle_lifecycle_state(self, state: str) -> None:
        """Отслеживает видимость приложения и синхронизирует состояние уведомлений."""
        self._app_visible = state in ("show", "resume", "restart", "inactive")
        if self._app_visible and self.app_settings is not None:
            self._page.run_task(self._sync_foreground_service)

    def show_push_message(self, payload: dict):
        """Показывает входящее уведомление в карточке уведомлений."""
        self.home_view.notifications_view.add_message(payload)

    def show_push_error(self, message: str):
        """Пишет подробность в лог, а в карточке показывает краткую ошибку."""
        LOGGER.log("push_ui_error", level="ERROR", detail=message)
        self.home_view.notifications_view.set_error(message)

    def set_push_channels(self, channels: list[ChannelRecord]):
        """Обновляет индикатор и кнопки каналов в карточке уведомлений."""
        self.home_view.notifications_view.set_channels(
            [channel.to_dict() for channel in channels]
        )

    def _open_fullscreen_message(self, message: dict):
        """Открывает уведомление на весь экран для прочтения."""
        self._message_view_return = self.content_host.content
        title = str(message.get("title") or message.get("sender") or "Уведомление")
        body = str(
            message.get("body")
            or json.dumps(
                {k: v for k, v in message.items() if k not in ("title", "body", "id")},
                ensure_ascii=False,
            )
        )
        self._message_read_view = ft.Container(
            expand=True,
            bgcolor=ft.Colors.SURFACE,
            padding=20,
            content=ft.Column(
                expand=True,
                spacing=16,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    ft.Text(title, size=20, weight=ft.FontWeight.W_600),
                    ft.Text(body, size=15, selectable=True, expand=True),
                    ft.FilledButton(
                        "ОК", on_click=lambda e: self._close_fullscreen_message()
                    ),
                ],
            ),
        )
        self.content_host.content = self._message_read_view
        self._page.update()

    def _close_fullscreen_message(self) -> None:
        """Закрывает полноэкранное уведомление и возвращает прежний экран."""
        if self._message_read_view is None:
            return
        self.content_host.content = self._message_view_return or self.home_view
        self._message_read_view = None
        self._message_view_return = None
        self._page.update()

    def _delete_messages(self, message_ids: list[str]) -> None:
        """Удаляет выбранные уведомления из хранилища."""
        if self.channel_service is not None:
            self.channel_service.store.delete_messages(message_ids)

    def _clear_topic_history(self, topic: str) -> None:
        """Удаляет всю историю уведомлений выбранного приложения."""
        if self.channel_service is not None:
            self.channel_service.store.clear_topic(topic)

    def show_channel_message(self, message: dict):
        """Показывает сообщение канала, подставляя имя из сохранённой записи."""
        data = dict(message or {})
        if not data.get("sender") and self.channel_service is not None:
            channel = self.channel_service.store.get_by_topic(
                str(data.get("topic", ""))
            )
            if channel is not None:
                data["sender"] = channel.sender
        if not data.get("id") and self.channel_service is not None:
            data["id"] = self.channel_service.store.message_id(
                str(data.get("topic", "")), data
            )
        self.home_view.notifications_view.add_channel_message(data)

    def show_channel_history(self, topic: str, sender: str, messages: list):
        """Показывает историю сообщений выбранного канала."""
        self.home_view.notifications_view.show_channel_history(topic, sender, messages)

    def open_qr_scanner(self):
        """Открывает диалог со сканером QR-кода подключения."""
        self._qr_handled = False
        self._qr_scanner = QrScanner(on_detected=self._on_qr_detected)
        self._qr_dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text("Подключение по QR-коду"),
            content=ft.Container(width=320, height=320, content=self._qr_scanner),
            actions=[ft.TextButton("Отмена", on_click=self._close_qr_scanner)],
        )
        self._show_dialog(self._qr_dialog)

    def _close_qr_scanner(self, e=None):
        """Закрывает диалог сканера и освобождает камеру."""
        if self._qr_dialog is not None:
            self._hide_dialog()
            self._qr_dialog = None
        self._qr_scanner = None

    async def _on_qr_detected(self, e: QrDetectedEvent):
        """Обрабатывает распознанный QR: закрывает камеру и подключает канал."""
        if self._qr_handled:
            return
        self._qr_handled = True
        raw = e.raw or ""
        self._close_qr_scanner()
        await self._handle_channel_source(raw)

    def _connect_from_link(self, link: str):
        """Запускает подключение по ссылке, вставленной в карточку."""
        self._page.run_task(self.handle_channel_link, link)

    async def handle_channel_link(self, link: str):
        """Обрабатывает ссылку подключения, открытую или вставленную в приложении."""
        route = link_from_route(link)
        if route is None:
            self.show_push_error("Некорректная ссылка подключения")
            return
        await self._handle_channel_source(route)

    async def _handle_channel_source(self, raw: str):
        """Разбирает QR или ссылку и запускает подтверждение канала."""
        try:
            envelope = parse_link(raw) if looks_like_link(raw) else parse_envelope(raw)
        except EnvelopeError as error:
            self.show_push_error(str(error))
            return
        await self._connect_envelope(envelope)

    async def _connect_envelope(self, envelope: PushChannelEnvelope):
        """Подтверждает конверт через сервис каналов и обновляет UI."""
        if self.channel_service is None:
            self.show_push_error("Сервис push-каналов не настроен")
            return
        try:
            record = await self.channel_service.connect(envelope)
        except ChannelConfirmError as error:
            LOGGER.debug("push_channel_confirm_failed", error=str(error))
            self.show_push_error(str(error))
        except Exception as error:
            LOGGER.debug("push_channel_connect_failed", error=str(error))
            self.show_push_error(f"Ошибка подключения канала: {error}")
        else:
            self._show_message(f"Канал {record.sender} подключён")

    def _select_push_channel(self, topic: str):
        """Открывает историю сообщений выбранного канала."""
        if self.channel_service is None:
            return
        channel = self.channel_service.store.get_by_topic(topic)
        if channel is not None:
            self.show_channel_history(
                topic, channel.sender, self.channel_service.store.history(topic)
            )

    def _disconnect_push_channel(self, topic: str):
        """Запускает отписку и удаление канала по кнопке пользователя."""
        if self.channel_service is not None:
            self._page.run_task(self._do_disconnect, topic)

    async def _do_disconnect(self, topic: str):
        """Отписывается от топика и обновляет список каналов."""
        try:
            await self.channel_service.disconnect(topic)
            self._show_message("Канал удалён, история очищена")
        except Exception as error:
            self.show_push_error(f"Не удалось отписаться: {error}")

    async def _refresh_modules_info(self, force: bool = False):
        """Обновляет экран настроек из общего каталога модулей."""
        if (
            self._refreshing_modules_info
            or self.api_client is None
            or not self.connection_settings.api_token
        ):
            # Если нет подключения, блокируем кнопку обновления
            if self.settings_view:
                self.settings_view.refresh_modules_button.disabled = True
                self.settings_view._safe_update()
            return

        self._refreshing_modules_info = True
        if self.settings_view:
            self.settings_view.refresh_modules_button.disabled = True
            self.settings_view._safe_update()
        try:
            payload = await self._load_catalog(force=force)
            self.settings_view.set_installed_modules(self.installed_modules.installed())
            self._settings_modules_payload = payload
            self.settings_view.set_modules_info(payload)
        except Exception as error:
            LOGGER.log("modules_refresh_failed", level="ERROR", error=str(error))
            self.settings_view.modules_loading_text.value = f"Ошибка: {error!s}"
            self.settings_view.modules_loading_text.visible = True
        finally:
            self._refreshing_modules_info = False
            if self.settings_view:
                self.settings_view.refresh_modules_button.disabled = False
                self.settings_view._safe_update()
