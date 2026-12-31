"""Тесты нативного сервиса разрешений."""

import asyncio

from src.core.app_settings import AppSettings


class _Page:
    """Минимальная имитация страницы Flet."""

    def __init__(self):
        """Готовит список сервисов и диалог."""
        self.services = []
        self.dialog = None

    def update(self):
        """Пустое обновление."""
        return None

    def show_dialog(self, dialog):
        """Запоминает показанный диалог."""
        self.dialog = dialog

    def pop_dialog(self):
        """Закрывает диалог."""
        self.dialog = None


def test_permission_methods_use_method_channel(monkeypatch):
    """Проверка и запрос разрешения идут через нативный канал."""
    calls = []

    async def invoke(self, name, arguments=None, timeout=None):
        """Возвращает фиктивный результат метода."""
        calls.append(name)
        return {"hasPermission": True, "requestPermission": False}.get(name)

    monkeypatch.setattr(AppSettings, "_invoke_method", invoke)
    service = AppSettings()

    assert asyncio.run(service.has_permission()) is True
    assert asyncio.run(service.request_permission()) is False
    assert calls == ["hasPermission", "requestPermission"]


def test_background_and_exit_use_method_channel(monkeypatch):
    """Сворачивание в фон и выход идут через нативный канал."""
    calls = []

    async def invoke(self, name, arguments=None, timeout=None):
        """Возвращает фиктивный результат метода."""
        calls.append(name)
        return None

    monkeypatch.setattr(AppSettings, "_invoke_method", invoke)
    service = AppSettings()

    asyncio.run(service.background_app())

    assert calls == ["background"]


def test_foreground_and_notification_methods_use_method_channel(monkeypatch):
    """Foreground-сервис, разрешение и настройки каналов идут через нативный канал."""
    calls = []

    async def invoke(self, name, arguments=None, timeout=None):
        """Запоминает вызов и возвращает диагностику каналов."""
        calls.append((name, arguments))
        if name == "getNotificationDiagnostics":
            return {"sdk": 4, "mg": 4, "dnd": 1, "sound": False, "vibration": True}
        return None

    monkeypatch.setattr(AppSettings, "_invoke_method", invoke)
    service = AppSettings()

    asyncio.run(service.start_foreground())
    asyncio.run(service.stop_foreground())
    asyncio.run(service.has_notification_permission())
    asyncio.run(service.request_notification_permission_once())
    asyncio.run(service.open_notification_settings())
    asyncio.run(service.set_notification_options(False, True))
    assert asyncio.run(service.notification_diagnostics()) == {
        "sdk": 4,
        "mg": 4,
        "dnd": 1,
        "sound": False,
        "vibration": True,
    }

    assert calls == [
        ("startForeground", None),
        ("stopForeground", None),
        ("hasNotificationPermission", None),
        ("requestNotificationPermissionOnce", None),
        ("openNotificationSettings", None),
        ("setNotificationOptions", {"sound": False, "vibration": True}),
        ("getNotificationDiagnostics", None),
    ]


def test_prepare_storage_asks_before_choosing_directory(monkeypatch):
    """Диалог объяснения показывается до выбора папок."""
    from main import _prepare_storage

    page = _Page()
    service = AppSettings()

    async def has_permission(self):
        """Разрешение ещё не выдано."""
        return False

    async def request_permission(self):
        """Пользователь подтвердил разрешение."""
        return True

    monkeypatch.setattr(AppSettings, "has_permission", has_permission)
    monkeypatch.setattr(AppSettings, "request_permission", request_permission)

    async def scenario():
        """Открывает диалог, нажимает кнопку и дожидается запроса."""
        task = asyncio.create_task(_prepare_storage(page, service))
        await asyncio.sleep(0)
        assert page.dialog is not None
        assert page.dialog.title.value == "Доступ к файлам"
        page.dialog.actions[0].on_click(None)
        await task

    asyncio.run(scenario())
    assert page.dialog is None


def test_prepare_notifications_asks_once_on_first_launch(monkeypatch):
    """Разрешение на уведомления запрашивается один раз после пояснения."""
    from main import _prepare_notifications

    page = _Page()
    service = AppSettings()
    calls = []

    async def has_notification_permission(self):
        """Разрешение ещё не выдано."""
        calls.append("has")
        return False

    async def notification_diagnostics(self):
        """Запрос ещё не выполнялся."""
        return {"asked": False}

    async def request_notification_permission_once(self):
        """Пользователь разрешил уведомления."""
        calls.append("requestOnce")
        return True

    monkeypatch.setattr(AppSettings, "has_notification_permission", has_notification_permission)
    monkeypatch.setattr(AppSettings, "notification_diagnostics", notification_diagnostics)
    monkeypatch.setattr(
        AppSettings, "request_notification_permission_once", request_notification_permission_once
    )

    async def scenario():
        """Открывает диалог, нажимает «Продолжить» и дожидается запроса."""
        task = asyncio.create_task(_prepare_notifications(page, service))
        await asyncio.sleep(0)
        assert page.dialog is not None
        assert page.dialog.title.value == "Уведомления"
        page.dialog.actions[0].on_click(None)
        await task

    asyncio.run(scenario())
    assert page.dialog is None
    assert calls == ["has", "requestOnce"]


def test_prepare_notifications_skips_when_already_asked(monkeypatch):
    """Повторного системного диалога после отказа не возникает."""
    from main import _prepare_notifications

    page = _Page()
    service = AppSettings()

    async def has_notification_permission(self):
        """Разрешение не выдано."""
        return False

    async def notification_diagnostics(self):
        """Запрос уже выполнялся ранее."""
        return {"asked": True}

    monkeypatch.setattr(AppSettings, "has_notification_permission", has_notification_permission)
    monkeypatch.setattr(AppSettings, "notification_diagnostics", notification_diagnostics)

    asyncio.run(_prepare_notifications(page, service))
    assert page.dialog is None
