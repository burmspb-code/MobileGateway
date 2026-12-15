"""Локальный список подключённых модулей."""

from __future__ import annotations

import json
import os
from pathlib import Path

import flet as ft

KEY = "mg.installed_modules"
"""Ключ списка подключённых модулей в client_storage."""


class InstalledModulesStore:
    """Хранит список подключённых модулей приватно для приложения."""

    def __init__(self, page: ft.Page, path: Path | str | None = None):
        """Инициализирует хранилище и путь к резервному JSON-файлу."""
        self.page = page
        if path is None:
            path = Path(os.getenv("FLET_APP_STORAGE_DATA") or ".") / "installed_modules.json"
        self._fallback_path = Path(path)

    def installed(self) -> tuple[str, ...]:
        """Возвращает идентификаторы подключённых модулей."""
        data = self._read()
        if not isinstance(data, list):
            return ()
        return tuple(item for item in data if isinstance(item, str) and item)

    def add(self, module_id: str) -> None:
        """Добавляет модуль в список подключённых."""
        current = list(self.installed())
        if module_id not in current:
            current.append(module_id)
            self._write(current)

    def remove(self, module_id: str) -> None:
        """Удаляет модуль из списка подключённых."""
        self._write([item for item in self.installed() if item != module_id])

    def clear(self) -> None:
        """Очищает список подключённых модулей."""
        self._write([])

    def _read(self) -> object:
        """Читает список из client_storage или резервного JSON-файла."""
        storage = getattr(self.page, "client_storage", None)
        if storage is not None:
            try:
                value = storage.get(KEY)
                if isinstance(value, str):
                    return json.loads(value)
            except (TypeError, ValueError):
                pass
        try:
            return json.loads(self._fallback_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []

    def _write(self, modules: list[str]) -> None:
        """Записывает список в client_storage или резервный JSON-файл."""
        payload = json.dumps(modules)
        storage = getattr(self.page, "client_storage", None)
        if storage is not None:
            try:
                storage.set(KEY, payload)
                return
            except Exception:
                pass
        self._fallback_path.parent.mkdir(parents=True, exist_ok=True)
        self._fallback_path.write_text(payload, encoding="utf-8")
