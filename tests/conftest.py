"""Общая изоляция хранилища для тестов."""

import pytest

from src.core import storage_paths


@pytest.fixture(autouse=True)
def isolated_storage(monkeypatch, tmp_path):
    """Направляет папки приложения во временный каталог теста."""
    monkeypatch.setenv("EXTERNAL_STORAGE", str(tmp_path))
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(tmp_path / "private"))
    storage_paths.reset()
    yield
    storage_paths.reset()
