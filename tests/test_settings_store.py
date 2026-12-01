"""Тесты хранилища настроек подключения."""

from src.core.settings_store import SettingsStore


class _FakeStorage:
    """Имитация client_storage страницы Flet."""

    def __init__(self, values: dict):
        """Сохраняет тестовые значения."""
        self._values = values

    def get(self, key: str):
        """Возвращает значение по ключу."""
        return self._values.get(key)

    def set(self, key: str, value):
        """Записывает значение по ключу."""
        self._values[key] = value


class _FakePage:
    """Имитация страницы Flet с client_storage."""

    def __init__(self, storage: _FakeStorage):
        """Принимает хранилище для теста."""
        self.client_storage = storage


def test_legacy_health_key_is_ignored():
    """Устаревший ключ health_endpoint не попадает в настройки."""
    storage = _FakeStorage(
        {
            "mg.api_url": "https://example.test",
            "mg.api_token": "saved-token",
            "mg.health_endpoint": "/health",
            "mg.timeout": 5.0,
        }
    )
    settings = SettingsStore(_FakePage(storage)).load()

    assert settings.api_url == "https://example.test"
    assert settings.api_token == "saved-token"
    assert settings.timeout == 5.0
    assert not hasattr(settings, "health_endpoint")
