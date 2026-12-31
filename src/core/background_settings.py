"""Хранит настройки показа уведомлений при работе в фоне, звука и вибрации."""

from __future__ import annotations

import json
import os
from pathlib import Path

import flet as ft


class BackgroundSettings:
    """Хранит флаги всплывающего окна, звука и вибрации отдельно от подключения."""

    KEYS = {
        "popup": "mg.background_notifications",
        "sound": "mg.notification_sound",
        "vibration": "mg.notification_vibration",
    }
    DEFAULTS = {"popup": False, "sound": True, "vibration": True}

    def __init__(self, page: ft.Page):
        """Инициализирует хранилище и путь к резервному JSON-файлу."""
        self.page = page
        storage_dir = os.getenv("FLET_APP_STORAGE_DATA") or "."
        self._fallback_path = Path(storage_dir) / "background_notifications.json"

    @staticmethod
    def _parse_bool(value) -> bool:
        """Приводит сохранённое значение флага к bool."""
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() in ("1", "true", "yes", "on")

    def load(self, key: str = "popup") -> bool:
        """Возвращает сохранённый флаг по ключу или значение по умолчанию."""
        storage_key = self.KEYS[key]
        storage = getattr(self.page, "client_storage", None)
        if storage is not None:
            try:
                value = storage.get(storage_key)
                if value is not None:
                    return self._parse_bool(value)
            except Exception:
                pass
        try:
            if self._fallback_path.exists():
                data = json.loads(self._fallback_path.read_text(encoding="utf-8"))
                if storage_key in data:
                    return self._parse_bool(data[storage_key])
        except Exception:
            pass
        return self.DEFAULTS[key]

    def load_all(self) -> dict[str, bool]:
        """Возвращает все три флага сразу."""
        return {key: self.load(key) for key in self.KEYS}

    def save(self, enabled: bool, key: str = "popup") -> None:
        """Сохраняет флаг в client_storage или резервный JSON-файл."""
        storage_key = self.KEYS[key]
        value = bool(enabled)
        storage = getattr(self.page, "client_storage", None)
        if storage is not None:
            try:
                storage.set(storage_key, value)
                return
            except Exception:
                pass
        try:
            data = {}
            if self._fallback_path.exists():
                data = json.loads(self._fallback_path.read_text(encoding="utf-8"))
            data[storage_key] = value
            self._fallback_path.parent.mkdir(parents=True, exist_ok=True)
            self._fallback_path.write_text(
                json.dumps(data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass
