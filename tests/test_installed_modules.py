"""Тесты хранилища подключённых модулей."""

import json
from pathlib import Path
from unittest.mock import MagicMock

from src.core.installed_modules import KEY, InstalledModulesStore


def test_store_uses_client_storage():
    """Список сохраняется в client_storage и читается оттуда."""
    page = MagicMock()
    values = {}
    page.client_storage.get.side_effect = lambda key: values.get(key)
    page.client_storage.set.side_effect = lambda key, value: values.__setitem__(key, value)
    store = InstalledModulesStore(page)

    assert store.installed() == ()
    store.add("camera")
    assert json.loads(values[KEY]) == ["camera"]
    assert store.installed() == ("camera",)
    store.add("camera")
    assert store.installed() == ("camera",)
    store.remove("camera")
    assert store.installed() == ()


def test_store_falls_back_to_json(tmp_path: Path):
    """Без client_storage список хранится в резервном JSON-файле."""
    page = MagicMock()
    page.client_storage = None
    path = tmp_path / "installed_modules.json"
    store = InstalledModulesStore(page, path)

    store.add("health")
    assert json.loads(path.read_text(encoding="utf-8")) == ["health"]
    assert InstalledModulesStore(page, path).installed() == ("health",)
