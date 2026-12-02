"""Тесты индикации подключения на главном экране."""

import asyncio

import flet as ft

from src.core.api_client import TokenCheckResult
from src.core.config import ConnectionSettings
from src.ui.app_shell import AppShell


class _Page:
    """Минимальная имитация страницы Flet."""

    def __init__(self):
        """Создаёт страницу без дополнительных возможностей."""
        self.appbar = None

    def update(self):
        """Пустое обновление."""
        return None

    def run_task(self, coroutine):
        """Закрывает корутину, не запуская её."""
        coroutine.close()


class _ApiClient:
    """Имитация клиента с заданным результатом проверки токена."""

    def __init__(self, result: TokenCheckResult):
        """Сохраняет результат проверки."""
        self._result = result

    async def check_token(self, settings: ConnectionSettings) -> TokenCheckResult:
        """Возвращает заданный результат."""
        return self._result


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


def _shell(settings: ConnectionSettings) -> AppShell:
    """Создаёт каркас приложения с фиктивной страницей."""
    return AppShell(_Page(), settings_store=_Store(settings))


def test_action_cards_always_visible():
    """Карточки действий остаются на экране даже без настроек."""
    shell = _shell(ConnectionSettings())

    assert shell.home_view.testing_card.visible is True
    assert shell.home_view.camera_card.visible is True
    assert shell.home_view.health_check_button.disabled is True
    assert shell.home_view.camera_button.disabled is True


def test_action_buttons_enabled_when_configured():
    """С адресом и токеном кнопки действий активны."""
    shell = _shell(ConnectionSettings(api_url="https://example.test", api_token="token"))

    assert shell.home_view.health_check_button.disabled is False
    assert shell.home_view.camera_button.disabled is False


def test_status_green_when_token_exists():
    """С токеном индикатор зелёный и говорит «Подключено»."""
    shell = _shell(ConnectionSettings(api_url="https://example.test", api_token="token"))

    assert shell.home_view.status_dot.tooltip == "Подключено"
    assert shell.home_view.status_dot.bgcolor == ft.Colors.GREEN_500


def test_status_red_without_token():
    """С адресом, но без токена индикатор красный."""
    shell = _shell(ConnectionSettings(api_url="https://example.test"))

    assert shell.home_view.status_dot.tooltip == "Не авторизован"
    assert shell.home_view.status_dot.bgcolor == ft.Colors.RED_500


def test_status_grey_without_address():
    """Без адреса сервера индикатор серый."""
    shell = _shell(ConnectionSettings())

    assert shell.home_view.status_dot.tooltip == "Не настроено"
    assert shell.home_view.status_dot.bgcolor == ft.Colors.GREY_400


def test_startup_check_marks_expired_token_red():
    """При истёкшем токене после проверки индикатор красный и есть предупреждение."""
    shell = _shell(ConnectionSettings(api_url="https://example.test", api_token="old"))
    shell.api_client = _ApiClient(TokenCheckResult(False, "Токен истёк — выполните вход"))

    asyncio.run(shell._validate_session())

    assert shell.home_view.status_dot.tooltip == "Ошибка подключения"
    assert shell.home_view.status_dot.bgcolor == ft.Colors.RED_500
    assert "истёк" in shell.home_view.health_result_text.value


def test_startup_check_marks_valid_token_green():
    """При действующем токене после проверки индикатор зелёный."""
    shell = _shell(ConnectionSettings(api_url="https://example.test", api_token="fresh"))
    shell.api_client = _ApiClient(TokenCheckResult(True, "Токен действителен."))

    asyncio.run(shell._validate_session())

    assert shell.home_view.status_dot.tooltip == "Подключено"
    assert shell.home_view.status_dot.bgcolor == ft.Colors.GREEN_500
