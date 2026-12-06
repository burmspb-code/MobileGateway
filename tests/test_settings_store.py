"""Тесты хранилища настроек подключения."""

from src.core.settings_store import SettingsStore


class _FakeStorage:
    """Имитация client_storage страницы Flet."""

    def __init__(self, values: dict | None = None):
        """Сохраняет тестовые значения."""
        self._values = values or {}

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


def _store(storage: _FakeStorage) -> SettingsStore:
    """Создаёт хранилище с фиктивной страницей."""
    return SettingsStore(_FakePage(storage))


def test_empty_storage_defaults_to_saving_session(tmp_path):
    """Без сохранённых данных флаг сохранения сессии включён по умолчанию."""
    store = _store(_FakeStorage())
    store._fallback_path = tmp_path / "connection_settings.json"
    settings = store.load()

    assert settings.save_session is True
    assert settings.api_url == ""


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
    settings = _store(storage).load()

    assert settings.api_url == "https://example.test"
    assert settings.api_token == "saved-token"
    assert settings.timeout == 5.0
    assert not hasattr(settings, "health_endpoint")


def test_session_saves_login_but_not_password():
    """При включённом флаге сохраняются логин и токен, но не пароль."""
    from src.core.config import ConnectionSettings

    storage = _FakeStorage({"mg.password": "stale-secret"})
    _store(storage).save(
        ConnectionSettings(
            api_url="https://example.test",
            api_token="token",
            username="mib_cam",
            password="secret",
            save_session=True,
        )
    )

    assert storage.get("mg.username") == "mib_cam"
    assert storage.get("mg.password") in (None, "")
    assert storage.get("mg.api_token") == "token"
    assert storage.get("mg.save_session") is True


def test_password_is_not_loaded_from_storage():
    """Даже если старый пароль сохранён, он не попадает в настройки и удаляется."""
    storage = _FakeStorage({"mg.password": "stale-secret", "mg.username": "mib_cam"})
    store = _store(storage)
    settings = store.load()

    assert settings.password == ""
    assert settings.username == "mib_cam"
    assert storage.get("mg.password") in (None, "")


def test_session_is_cleared_when_disabled():
    """При выключенном флаге сохранённые данные удаляются."""
    from src.core.config import ConnectionSettings

    storage = _FakeStorage({"mg.api_url": "https://example.test", "mg.api_token": "old"})
    _store(storage).save(ConnectionSettings(save_session=False))

    assert storage.get("mg.api_url") in (None, "")
    assert storage.get("mg.api_token") in (None, "")
    assert storage.get("mg.save_session") in (None, "")


def test_loading_disabled_session_returns_empty_settings():
    """При выключенном флаге даже старые данные не загружаются."""
    storage = _FakeStorage(
        {
            "mg.api_url": "https://example.test",
            "mg.api_token": "old",
            "mg.save_session": "false",
        }
    )
    settings = _store(storage).load()

    assert settings.api_url == ""
    assert settings.api_token == ""
    assert settings.save_session is False
