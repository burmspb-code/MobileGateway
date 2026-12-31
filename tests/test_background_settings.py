"""Тесты настроек всплывающего окна, звука и вибрации уведомлений."""

from src.core.background_settings import BackgroundSettings


class _Storage:
    """Минимальная имитация client_storage страницы Flet."""

    def __init__(self):
        """Готовит словарь сохранённых значений."""
        self.values = {}

    def get(self, key):
        """Возвращает значение по ключу."""
        return self.values.get(key)

    def set(self, key, value):
        """Записывает значение по ключу."""
        self.values[key] = str(value)


class _Page:
    """Минимальная имитация страницы Flet с client_storage."""

    def __init__(self, storage=None):
        """Задаёт хранилище или оставляет его отсутствующим."""
        self.client_storage = storage


def test_background_settings_defaults(tmp_path, monkeypatch):
    """По умолчанию окно выключено, звук и вибрация включены."""
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(tmp_path))
    settings = BackgroundSettings(_Page())

    assert settings.load_all() == {"popup": False, "sound": True, "vibration": True}


def test_background_settings_saves_and_loads_in_storage(tmp_path, monkeypatch):
    """Все флаги сохраняются и читаются из client_storage независимо."""
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(tmp_path))
    storage = _Storage()
    page = _Page(storage)
    settings = BackgroundSettings(page)

    settings.save(True, "popup")
    settings.save(False, "sound")
    settings.save(False, "vibration")

    assert BackgroundSettings(page).load_all() == {
        "popup": True,
        "sound": False,
        "vibration": False,
    }


def test_background_settings_falls_back_to_json(tmp_path, monkeypatch):
    """Без client_storage флаги хранятся в резервном JSON-файле."""
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(tmp_path))
    settings = BackgroundSettings(_Page())

    settings.save(True, "popup")
    settings.save(False, "vibration")

    assert (tmp_path / "background_notifications.json").is_file()
    assert BackgroundSettings(_Page()).load("popup") is True
    assert BackgroundSettings(_Page()).load("vibration") is False
    assert BackgroundSettings(_Page()).load("sound") is True
