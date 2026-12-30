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
    asyncio.run(service.exit_app())

    assert calls == ["background", "exit"]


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
