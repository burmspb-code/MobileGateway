"""Тесты индикации подключения на главном экране."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import flet as ft
import pytest

from src.core import storage_paths
from src.core.api_client import ApiClient, TokenCheckResult
from src.core.app_settings import AppSettings
from src.core.config import ConnectionSettings
from src.ui.app_shell import AppShell


@pytest.fixture(autouse=True)
def clean_module_storage(monkeypatch, tmp_path):
    """Изолирует папки и список подключённых модулей для каждого теста."""
    monkeypatch.setenv("EXTERNAL_STORAGE", str(tmp_path))
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(tmp_path / "private"))
    storage_paths.reset()
    yield
    storage_paths.reset()


class _RootView:
    """Имитация корневого view Flet с подтверждением системного возврата."""

    def __init__(self):
        """Готовит список ответов на запрос возврата назад."""
        self.can_pop = True
        self.on_confirm_pop = None
        self.confirmations: list[bool] = []

    async def confirm_pop(self, should_pop: bool) -> None:
        """Запоминает ответ на запрос системного возврата."""
        self.confirmations.append(should_pop)


class _Page:
    """Минимальная имитация страницы Flet."""

    def __init__(self):
        """Создаёт страницу без дополнительных возможностей."""
        self.appbar = None
        self.services = []
        self.dialog = None
        self.views = [_RootView()]

    def show_dialog(self, dialog):
        """Запоминает открытый диалог."""
        self.dialog = dialog

    def pop_dialog(self):
        """Закрывает запомненный диалог."""
        self.dialog = None

    def update(self):
        """Пустое обновление."""
        return None

    def run_task(self, coroutine):
        """Игнорирует задачу, не запуская её."""
        pass


class _Channel:
    """Фиктивная запись канала."""

    def __init__(self, topic: str):
        """Сохраняет топик канала."""
        self.topic = topic


class _ChannelStore:
    """Фиктивное хранилище каналов."""

    def __init__(self, topics: list[str]):
        """Сохраняет список топиков."""
        self._topics = list(topics)

    def channels(self) -> list[_Channel]:
        """Возвращает все сохранённые каналы."""
        return [_Channel(topic) for topic in self._topics]

    def remove(self, topic: str) -> None:
        """Удаляет канал по топику."""
        if topic in self._topics:
            self._topics.remove(topic)


class _ChannelService:
    """Фиктивный сервис push-каналов."""

    def __init__(self, topics: list[str]):
        """Готовит хранилище и список отписок."""
        self.store = _ChannelStore(topics)
        self.disconnected: list[str] = []

    async def disconnect(self, topic: str) -> bool:
        """Имитирует отписку от топика."""
        self.store.remove(topic)
        self.disconnected.append(topic)
        return True


class _ApiClient:
    """Имитация клиента с заданным результатом проверки токена."""

    def __init__(
        self,
        result: TokenCheckResult,
        live_result: dict | None = None,
        live_info: dict | None = None,
    ):
        """Сохраняет результат проверки, живой токен и параметры потока."""
        self._result = result
        self._live_result = live_result or {}
        self._live_info = live_info or {}

    async def check_token(self, settings: ConnectionSettings) -> TokenCheckResult:
        """Возвращает заданный результат."""
        return self._result

    async def get_camera_live_token(self, settings: ConnectionSettings) -> dict:
        """Возвращает заданный адрес live-потока."""
        return self._live_result

    async def get_camera_live_info(
        self, settings: ConnectionSettings, token: str, quality: str = "main"
    ) -> dict:
        """Возвращает заданные параметры забронированного потока."""
        return self._live_info

    async def get_camera_live_playlist(
        self, settings: ConnectionSettings, quality: str, token: str
    ) -> str:
        """Имитирует мастер-плейлист без параметров кодирования."""
        return ""

    async def get_camera_snapshot(
        self, settings: ConnectionSettings, event_id: str
    ) -> bytes:
        """Возвращает фиктивные байты снимка."""
        return b"snapshot"

    async def get_camera_clip(
        self, settings: ConnectionSettings, event_id: str
    ) -> bytes:
        """Возвращает фиктивные байты клипа."""
        return b"clip"

    async def get_camera_media(
        self, settings: ConnectionSettings, url: str, range_header: str | None = None
    ) -> bytes:
        """Возвращает фиктивные байты медиа по готовому URL."""
        return b"media"

    async def get_capabilities(self, settings: ConnectionSettings) -> list:
        """Возвращает пустой список панелей."""
        return []

    async def get_modules_info(self, settings: ConnectionSettings):
        """Имитация получения информации о модулях."""
        return None


class _Store:
    """Имитация хранилища с заданными настройками."""

    def __init__(self, settings: ConnectionSettings):
        """Сохраняет настройки для теста."""
        self._settings = settings

    def load(self) -> ConnectionSettings:
        """Возвращает заданные настройки."""
        return self._settings

    def save(self, settings: ConnectionSettings) -> None:
        """Ничего не сохраняет."""
        return None

    def clear(self) -> None:
        """Имитирует удаление сохранённых настроек."""
        self._settings = ConnectionSettings(save_session=False)


def _shell(settings: ConnectionSettings) -> AppShell:
    """Создаёт каркас приложения с фиктивной страницей."""
    return AppShell(_Page(), settings_store=_Store(settings))


def test_clear_credentials_requires_confirmation():
    """Учётные данные удаляются только после подтверждения в диалоге."""
    page = _Page()
    store = _Store(
        ConnectionSettings(api_url="https://example.test", api_token="token")
    )
    shell = AppShell(page, settings_store=store)

    asyncio.run(shell.clear_credentials())
    assert page.dialog.title.value == "Удалить учётные данные?"

    asyncio.run(shell._accept_destructive())
    assert page.dialog is None
    assert shell.connection_settings.api_url == ""
    assert shell.settings_view.clear_credentials_button.disabled


def test_clear_credentials_full_disconnect():
    """Удаление данных отписывает от топиков и сбрасывает модули."""
    page = _Page()
    store = _Store(
        ConnectionSettings(api_url="https://example.test", api_token="token")
    )
    channel_service = _ChannelService(["topic-1"])
    shell = AppShell(
        page, settings_store=store, channel_service=channel_service
    )
    shell.installed_modules.add("camera")
    storage_paths.register("camera", ("video",))

    asyncio.run(shell.clear_credentials())
    assert "Текущий сервер будет отключен" in page.dialog.content.value

    asyncio.run(shell._accept_destructive())

    assert channel_service.disconnected == ["topic-1"]
    assert shell.installed_modules.installed() == ()
    assert storage_paths.registered_modules() == ()
    assert shell.connection_settings.api_url == ""
    assert not shell.home_view.module_panels.controls


def test_delete_storage_requires_confirmation():
    """Папка приложения удаляется только после подтверждения."""
    page = _Page()
    shell = AppShell(page, settings_store=_Store(ConnectionSettings()))
    storage_paths.ensure_base_dirs()
    (storage_paths.root() / storage_paths.APP_FOLDER / "note.txt").write_text(
        "data", encoding="utf-8"
    )
    assert storage_paths.app_folder_exists()

    asyncio.run(shell.delete_storage())
    assert page.dialog.title.value == "Удалить папку приложения?"

    asyncio.run(shell._accept_destructive())
    assert not storage_paths.app_folder_exists()
    assert shell.settings_view.delete_storage_button.disabled


def test_saving_credentials_unlocks_delete_button():
    """После сохранения данных кнопка удаления разблокируется сразу."""
    page = _Page()
    shell = AppShell(page, settings_store=_Store(ConnectionSettings()))
    shell.open_settings()
    assert shell.settings_view.clear_credentials_button.disabled

    shell._on_settings_saved(
        ConnectionSettings(api_url="https://example.test", api_token="token")
    )

    assert not shell.settings_view.clear_credentials_button.disabled


def test_catalog_is_fetched_once_for_both_screens():
    """Главный экран и настройки используют один запрос каталога."""
    page = _Page()
    client = MagicMock()
    client.get_modules_info = AsyncMock(
        return_value=MagicMock(total=0, present=0, enabled=0, modules=[])
    )
    shell = AppShell(
        page,
        settings_store=_Store(
            ConnectionSettings(api_url="https://example.test", api_token="token")
        ),
        api_client=client,
    )

    asyncio.run(shell._refresh_capabilities())
    asyncio.run(shell._refresh_modules_info())

    assert client.get_modules_info.await_count == 1


def test_open_settings_disables_buttons_when_nothing_left():
    """При входе в настройки кнопки заблокированы, если данные уже удалены."""
    page = _Page()
    shell = AppShell(page, settings_store=_Store(ConnectionSettings()))
    storage_paths.delete_app_folder()

    shell.open_settings()

    assert shell.settings_view.clear_credentials_button.disabled
    assert shell.settings_view.delete_storage_button.disabled


def test_show_logs_dialog():
    """Кнопка просмотра логов открывает диалог со списком файлов."""
    page = _Page()
    shell = AppShell(page, settings_store=_Store(ConnectionSettings()))

    asyncio.run(shell.show_logs())

    assert page.dialog is not None
    assert page.dialog.title.value == "Служебные логи"
    assert len(page.dialog.content.controls) == 1
    assert page.dialog.content.controls[0].selectable
    shell._close_logs_dialog()
    assert page.dialog is None


def test_open_settings_auto_refreshes_modules():
    """При входе в настройки обновление модулей запускается само."""
    page = _TaskPage()
    shell = AppShell(
        page,
        settings_store=_Store(
            ConnectionSettings(api_url="https://example.test", api_token="token")
        ),
        api_client=ApiClient(),
    )

    shell.open_settings()

    assert shell.current_view == "settings"
    assert any(
        task.__qualname__.endswith("_refresh_modules_info") for task in page.tasks
    )


def test_request_storage_opens_native_settings(monkeypatch):
    """Кнопка запроса доступа вызывает нативный сервис настроек."""
    calls = []

    async def open_details(self):
        """Имитирует открытие системных настроек."""
        calls.append("settings")

    monkeypatch.setattr(AppSettings, "open_app_details", open_details)
    shell = _shell(ConnectionSettings())

    asyncio.run(shell.request_storage())

    assert calls == ["settings"]


def test_request_storage_shows_fallback_on_error(monkeypatch):
    """При ошибке нативного сервиса пользователь получает подсказку."""
    async def failed(self):
        """Имитирует недоступность нативного сервиса."""
        raise RuntimeError("method channel unavailable")

    monkeypatch.setattr(AppSettings, "open_app_details", failed)
    shell = _shell(ConnectionSettings())

    asyncio.run(shell.request_storage())

    assert "Настройках" in shell.home_view.action_result_text.value


def test_installed_module_restores_folders_on_startup(tmp_path):
    """Ранее подключённый модуль восстанавливает папки при запуске."""
    config = tmp_path / "private"
    config.mkdir()
    (config / "installed_modules.json").write_text('["camera"]', encoding="utf-8")

    shell = _shell(ConnectionSettings(api_url="https://example.test", api_token="token"))

    assert shell.installed_modules.installed() == ("camera",)
    assert "camera" in storage_paths.registered_modules()
    assert (tmp_path / "MobileGateway" / "camera" / "video").is_dir()
    assert not (tmp_path / "MobileGateway" / "health").exists()


def test_storage_dialog_explains_permission(monkeypatch, tmp_path):
    """Если публичный корень недоступен, показывается объяснение доступа."""
    blocked = tmp_path / "blocked"
    blocked.write_text("", encoding="utf-8")
    monkeypatch.setenv("EXTERNAL_STORAGE", str(blocked))
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(tmp_path / "private"))
    page = _Page()

    AppShell(page, settings_store=_Store(ConnectionSettings()))

    assert page.dialog is not None
    assert page.dialog.title.value == "Доступ к файлам"
    assert "системной папке приложения" in page.dialog.content.value
    assert "MobileGateway" in page.dialog.content.value
    assert [action.content for action in page.dialog.actions] == ["Открыть настройки"]


def test_start_without_connection_does_not_poll_modules():
    """Без токена при старте нет повторяющихся запросов и вечного «Загрузка»."""
    page = _TaskPage()
    shell = AppShell(
        page,
        settings_store=_Store(
            ConnectionSettings(api_url="https://example.test", api_token="")
        ),
        api_client=MagicMock(),
    )

    assert not any("refresh" in getattr(task, "__name__", "") for task in page.tasks)
    assert not shell.home_view.loading_text.visible
    assert shell.home_view.refresh_button.disabled
    assert (
        shell.home_view.modules_container.controls[0].value
        == "Доступно после подключения к серверу."
    )


def test_appbar_shows_app_icon_without_settings_gear():
    """В шапке иконка приложения перед названием, шестерёнки настроек нет."""
    from src.ui.styles import APP_BG

    shell = _shell(ConnectionSettings())
    title_row = shell._page.appbar.title
    assert isinstance(title_row, ft.Row)
    assert isinstance(title_row.controls[0], ft.Image)
    assert title_row.controls[0].src == "icon.png"
    assert title_row.controls[1] is shell.title
    assert not shell._page.appbar.actions
    assert shell.content_host.bgcolor == APP_BG


def test_open_camera_module_view_and_back():
    """Кнопка панели открывает окно камеры, «Назад» возвращает домой."""
    shell = _shell(ConnectionSettings(api_url="https://example.test", api_token="token"))

    shell.connect_module("camera")
    shell.open_module("camera")

    assert shell.current_view == "module:camera"
    assert shell.content_host.content is shell.camera_view
    assert shell.title.value == "Камера"
    assert shell.back_button.visible
    assert not shell._page.appbar.actions

    shell._go_back(None)

    assert shell.current_view == "home"
    assert shell.content_host.content is shell.home_view
    assert not shell.back_button.visible
    assert not shell._page.appbar.actions


def test_open_health_module_hides_settings_button():
    """В окне здоровья шестерёнка настроек подключения не показывается."""
    shell = _shell(ConnectionSettings(api_url="https://example.test", api_token="token"))

    shell.connect_module("health")
    shell.open_module("health")

    assert shell.current_view == "module:health"
    assert shell.back_button.visible
    assert not shell._page.appbar.actions


class _TaskPage(_Page):
    """Страница, запоминающая корутины вместо их запуска."""

    def __init__(self):
        """Готовит список переданных корутин."""
        super().__init__()
        self.tasks = []

    def run_task(self, coroutine):
        """Сохраняет задачу, не запуская её."""
        self.tasks.append(coroutine)


def test_opening_camera_refreshes_indicator():
    """При входе в окно камеры запускается обновление индикатора."""
    page = _TaskPage()
    shell = AppShell(
        page,
        settings_store=_Store(
            ConnectionSettings(api_url="https://example.test", api_token="token")
        ),
    )

    shell.connect_module("camera")
    shell.open_module("camera")

    assert any(
        task.__qualname__.endswith("refresh_indicator") for task in page.tasks
    )


def test_camera_view_has_save_callbacks_and_file_picker():
    """Окно камеры получает диалог сохранения и источники байтов медиа."""
    page = _Page()
    shell = AppShell(
        page,
        settings_store=_Store(
            ConnectionSettings(api_url="https://example.test", api_token="token")
        ),
        api_client=_ApiClient(TokenCheckResult(True, "Токен действителен.")),
    )

    assert any(isinstance(service, ft.FilePicker) for service in page.services)
    assert shell.camera_view.file_picker is shell.file_picker
    assert asyncio.run(shell.camera_view.on_save_snapshot({"id": "e1"})) == b"snapshot"
    assert asyncio.run(shell.camera_view.on_save_clip({"id": "e1"})) == b"clip"


def test_open_health_module_view_and_back():
    """Окно здоровья открывается по имени модуля и возвращает домой."""
    shell = _shell(ConnectionSettings(api_url="https://example.test", api_token="token"))

    shell.connect_module("health")
    shell.open_module("health")

    assert shell.current_view == "module:health"
    assert shell.content_host.content is shell.health_view
    assert shell.title.value == "Здоровье сервера"
    assert shell.back_button.visible

    shell._go_back(None)
    assert shell.current_view == "home"


def test_status_green_when_token_exists():
    """С токеном индикатор зелёный и говорит «Подключено»."""
    shell = _shell(ConnectionSettings(api_url="https://example.test", api_token="token"))

    shell.update_connection_status(
        status="Подключено",
        details="Адрес: https://example.test\nТокен получен, можно работать.",
        is_configured=True
    )

    assert shell.home_view.status_dot.tooltip == "Подключено"
    assert shell.home_view.status_dot.bgcolor == ft.Colors.GREEN_500


def test_status_red_without_token():
    """С адресом, но без токена индикатор красный."""
    shell = _shell(ConnectionSettings(api_url="https://example.test"))

    shell.update_connection_status(
        status="Не авторизован",
        details="Адрес: https://example.test\nТокен не получен — откройте настройки и выполните вход.",
        is_configured=True
    )

    assert shell.home_view.status_dot.tooltip == "Не авторизован"
    assert shell.home_view.status_dot.bgcolor == ft.Colors.RED_500


def test_status_grey_without_address():
    """Без адреса сервера индикатор серый."""
    shell = _shell(ConnectionSettings())

    shell.update_connection_status(
        status="Не настроено",
        details="Адрес сервера не задан. Откройте настройки для подключения.",
        is_configured=False
    )

    assert shell.home_view.status_dot.tooltip == "Не настроено"
    assert shell.home_view.status_dot.bgcolor == ft.Colors.GREY_400


def test_startup_check_marks_expired_token_red():
    """При истёкшем токене после проверки индикатор красный и есть предупреждение."""
    shell = _shell(ConnectionSettings(api_url="https://example.test", api_token="old"))
    shell.api_client = _ApiClient(TokenCheckResult(False, "Токен истёк — выполните вход"))

    asyncio.run(shell._validate_session())

    assert shell.home_view.status_dot.tooltip == "Ошибка подключения"
    assert shell.home_view.status_dot.bgcolor == ft.Colors.RED_500


def test_startup_check_marks_valid_token_green():
    """При действующем токене после проверки индикатор зелёный."""
    shell = _shell(ConnectionSettings(api_url="https://example.test", api_token="fresh"))
    shell.api_client = _ApiClient(TokenCheckResult(True, "Токен действителен."))

    asyncio.run(shell._validate_session())

    assert shell.home_view.status_dot.tooltip == "Подключено"
    assert shell.home_view.status_dot.bgcolor == ft.Colors.GREEN_500
    assert shell.home_view.action_result_text.value == ""
    assert shell.home_view.connection_details.value.count("Токен") == 1


def test_live_url_does_not_duplicate_api_suffix():
    """Live-адрес не содержит дубль /api при адресе сервера с таким суффиксом."""
    shell = _shell(ConnectionSettings(api_url="https://example.test/api", api_token="token"))
    shell.api_client = _ApiClient(
        TokenCheckResult(True, "Токен действителен."),
        {
            "url": "/api/mib/camera/live/main.m3u8?token=x",
            "token": "x",
            "expires_in": 600,
        },
        {
            "quality": "main",
            "playlist_url": "/api/mib/camera/live/hls/playlist.m3u8?id=07&token=x",
            "codec": "hvc1.1.6.L153.B0",
            "bitrate_bps": 192000,
            "width": 1280,
            "height": 720,
            "expires_in": 600,
        },
    )

    result = asyncio.run(shell._camera_live_data())

    assert result == {
        "url": (
            "https://example.test/api/mib/camera/live/hls/playlist.m3u8"
            "?id=07&token=x"
        ),
        "expires_in": 600,
        "quality": "main",
        "playlist": "",
        "codec": "hvc1.1.6.L153.B0",
        "hwdec": "no",
        "bitrate_bps": 192000,
        "width": 1280,
        "height": 720,
    }


def test_media_url_does_not_duplicate_api_prefix():
    """Относительный URL медиа использует базу без /api и сохраняет префикс."""
    shell = _shell(
        ConnectionSettings(api_url="https://example.test/prefix/api", api_token="token")
    )
    url = shell._media_url("/api/mib/camera/events/1/clip.mp4?token=x")

    assert url == "https://example.test/prefix/api/mib/camera/events/1/clip.mp4?token=x"


def test_media_url_keeps_absolute_address():
    """Абсолютный адрес медиа возвращается без изменений."""
    shell = _shell(ConnectionSettings(api_url="https://example.test/api"))

    assert shell._media_url("https://cdn.test/clip.mp4?token=x") == (
        "https://cdn.test/clip.mp4?token=x"
    )


def test_system_back_from_module_returns_home():
    """Аппаратная «Назад» из окна модуля возвращает на главный экран."""
    shell = _shell(ConnectionSettings(api_url="https://example.test", api_token="token"))
    shell.connect_module("camera")
    shell.open_module("camera")

    asyncio.run(shell.handle_system_back(None))

    assert shell.current_view == "home"
    assert shell._page.dialog is None
    assert shell._page.views[0].confirmations == [False]


def test_system_back_from_camera_stops_live():
    """Возврат из окна камеры на главный экран останавливает live-поток."""
    shell = _shell(ConnectionSettings(api_url="https://example.test", api_token="token"))
    shell.connect_module("camera")
    shell.open_module("camera")
    shell.camera_view._live_active = True
    shell.camera_view.video.playlist = ["live"]

    asyncio.run(shell.handle_system_back(None))

    assert shell.current_view == "home"
    assert not shell.camera_view._live_active
    assert shell.camera_view.video.playlist == []
    assert not shell.camera_view.video_container.visible


def test_system_back_from_settings_returns_home():
    """Аппаратная «Назад» из настроек возвращает на главный экран."""
    shell = _shell(ConnectionSettings(api_url="https://example.test", api_token="token"))
    shell.open_settings()

    asyncio.run(shell.handle_system_back(None))

    assert shell.current_view == "home"
    assert shell._page.dialog is None
    assert shell._page.views[0].confirmations == [False]


def test_system_back_from_settings_with_unsaved_changes_asks_save():
    """При несохранённых настройках «Назад» предлагает сохранить их."""
    shell = _shell(ConnectionSettings(api_url="https://example.test", api_token="token"))
    shell.open_settings()
    shell.settings_view.api_url.value = "https://changed.test"

    asyncio.run(shell.handle_system_back(None))

    assert shell.current_view == "settings"
    assert shell._page.dialog.title.value == "Несохранённые изменения"
    assert shell._page.views[0].confirmations == [False]


def test_system_back_on_home_minimizes_app():
    """На главном экране «Назад» сворачивает приложение без диалога выхода."""
    calls: list[str] = []

    class _AppSettings:
        """Фиктивный сервис системных действий."""

        async def background_app(self) -> None:
            """Запоминает уход в фон."""
            calls.append("background")

    shell = _shell(ConnectionSettings(api_url="https://example.test", api_token="token"))
    shell.app_settings = _AppSettings()

    asyncio.run(shell.handle_system_back(None))

    assert shell.current_view == "home"
    assert shell._page.dialog is None
    assert calls == ["background"]
    assert shell._page.views[0].confirmations == [False]


def test_system_back_closes_open_dialog_first():
    """Открытый диалог закрывается первым нажатием «Назад»."""
    shell = _shell(ConnectionSettings(api_url="https://example.test", api_token="token"))
    shell._show_dialog(ft.AlertDialog(title=ft.Text("Служебные логи")))

    asyncio.run(shell.handle_system_back(None))

    assert shell._page.dialog is None
    assert shell._page.views[0].confirmations == [False]


def test_system_back_closes_external_dialog():
    """Диалог, показанный вне каркаса, закрывается до выхода на главный экран."""
    shell = _shell(ConnectionSettings(api_url="https://example.test", api_token="token"))
    shell._page.show_dialog(ft.AlertDialog(title=ft.Text("Доступ к файлам")))

    asyncio.run(shell.handle_system_back(None))

    assert shell._page.dialog is None
    assert shell._page.views[0].confirmations == [False]


def _run_task_page_tasks(page):
    """Выполняет корутины, собранные фиктивной страницей задач."""
    for task in page.tasks:
        if isinstance(task, tuple):
            handler, *args = task
            asyncio.run(handler(*args))
        else:
            asyncio.run(task())
    page.tasks.clear()


class _ServiceAppSettings:
    """Фиктивный сервис для проверки foreground-режима уведомлений."""

    def __init__(self, granted: bool = True):
        """Готовит список нативных вызовов и состояние разрешения."""
        self.calls: list[str] = []
        self.granted = granted

    async def has_notification_permission(self) -> bool:
        """Возвращает состояние разрешения на уведомления."""
        self.calls.append("hasNotificationPermission")
        return self.granted

    async def request_notification_permission_once(self) -> bool:
        """Запоминает однократный запрос разрешения."""
        self.calls.append("requestNotificationPermissionOnce")
        return self.granted

    async def open_notification_settings(self) -> None:
        """Запоминает переход в системные настройки уведомлений."""
        self.calls.append("openNotificationSettings")

    async def start_foreground(self) -> None:
        """Запоминает запуск foreground-сервиса."""
        self.calls.append("startForeground")

    async def stop_foreground(self) -> None:
        """Запоминает остановку foreground-сервиса."""
        self.calls.append("stopForeground")

    async def notification_diagnostics(self) -> dict:
        """Возвращает фиктивную диагностику каналов."""
        return {"sdk": 4, "mg": 4, "dnd": 1, "enabled": self.granted}


def test_foreground_service_starts_on_launch_without_settings_card(monkeypatch, tmp_path):
    """При разрешённых уведомлениях FGS стартует при запуске, карточки настроек нет."""
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(tmp_path))
    page = _TaskPage()
    shell = AppShell(page, settings_store=_Store(ConnectionSettings()))
    service = _ServiceAppSettings()
    shell.app_settings = service
    page.tasks.clear()

    assert not hasattr(shell.settings_view, "background_notifications_checkbox")
    assert not hasattr(shell.settings_view, "sound_checkbox")
    assert shell._notification_banner.visible is False

    asyncio.run(shell._sync_foreground_service())
    assert "hasNotificationPermission" in service.calls
    assert "startForeground" in service.calls
    assert "requestNotificationPermissionOnce" not in service.calls


def test_notification_permission_denied_shows_banner_and_stops_service(monkeypatch, tmp_path):
    """При отказе в разрешении показывается плашка, FGS не запускается."""
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(tmp_path))
    page = _TaskPage()
    shell = AppShell(page, settings_store=_Store(ConnectionSettings()))
    service = _ServiceAppSettings(granted=False)
    shell.app_settings = service

    asyncio.run(shell._sync_foreground_service())
    assert shell._notification_banner.visible is True
    assert "stopForeground" in service.calls
    assert "startForeground" not in service.calls
    assert "requestNotificationPermissionOnce" not in service.calls


def test_notification_banner_opens_system_settings(monkeypatch, tmp_path):
    """Кнопка плашки открывает системные настройки уведомлений приложения."""
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(tmp_path))
    page = _TaskPage()
    shell = AppShell(page, settings_store=_Store(ConnectionSettings()))
    service = _ServiceAppSettings(granted=False)
    shell.app_settings = service

    asyncio.run(shell._open_notification_settings())
    assert service.calls == ["openNotificationSettings"]


def test_fullscreen_message_view_and_back():
    """Сообщение открывается на весь экран, «ОК» и «Назад» возвращают домой."""
    shell = _shell(ConnectionSettings())
    home = shell.content_host.content

    shell._open_fullscreen_message({"title": "Тревога", "body": "Полный текст"})
    assert shell.content_host.content is shell._message_read_view
    assert shell.content_host.content.content.controls[0].value == "Тревога"

    asyncio.run(shell.handle_system_back(None))
    assert shell.content_host.content is home
    assert shell._message_read_view is None

    shell._open_fullscreen_message({"title": "Ещё", "body": "Текст"})
    shell.content_host.content.content.controls[2].on_click(None)
    assert shell.content_host.content is home


def test_system_back_cancels_selection_first():
    """В режиме выбора «Назад» сбрасывает выбор, не сворачивая приложение."""
    shell = _shell(ConnectionSettings())
    calls: list[str] = []

    class _AppSettings:
        """Фиктивный сервис системных действий."""

        async def background_app(self) -> None:
            """Запоминает уход в фон."""
            calls.append("background")

    shell.app_settings = _AppSettings()
    view = shell.home_view.notifications_view
    view.set_channels([{"sender": "Daily Journal", "topic": "dj_1", "status": "active"}])
    view.show_channel_history(
        "dj_1", "Daily Journal", [{"id": "m1", "topic": "dj_1", "title": "Первое"}]
    )
    view.messages_list.controls[1].content.on_long_press(None)
    assert view._selection_mode is True

    asyncio.run(shell.handle_system_back(None))
    assert view._selection_mode is False
    assert calls == []
    assert shell._page.views[0].confirmations == [False]


def test_incoming_push_does_not_open_overlay():
    """Входящий push не поднимает встроенное окно — показ обеспечивает система."""
    shell = _shell(ConnectionSettings())
    shell.show_push_message({"title": "Тревога", "body": "Событие"})
    assert shell._page.dialog is None