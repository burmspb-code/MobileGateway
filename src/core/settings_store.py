"""Загрузка/сохранение ConnectionSettings."""

from __future__ import annotations

import json
import os
from pathlib import Path

import flet as ft

from src.core.config import ConnectionSettings


class SettingsStore:
    """Хранит настройки подключения: client_storage с fallback на JSON-файл."""

    KEYS = {
        "api_url": "mg.api_url",
        "api_token": "mg.api_token",
        "timeout": "mg.timeout",
        "username": "mg.username",
        "password": "mg.password",
        "save_session": "mg.save_session",
    }

    def __init__(self, page: ft.Page):
        """Инициализирует хранилище для страницы и путь к резервному файлу."""
        self.page = page
        storage_dir = os.getenv("FLET_APP_STORAGE_DATA") or "."
        self._fallback_path = Path(storage_dir) / "connection_settings.json"

    @staticmethod
    def _parse_bool(value) -> bool:
        """Приводит сохранённое значение флага к bool."""
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() in ("1", "true", "yes", "on")

    def load(self) -> ConnectionSettings:
        """Загружает настройки подключения, подставляя значения по умолчанию."""
        data = self._read_all()
        save_session = self._parse_bool(data.get(self.KEYS["save_session"], True))
        if not save_session:
            return ConnectionSettings(save_session=False).normalized()

        timeout_raw = data.get(self.KEYS["timeout"], 20.0)
        try:
            timeout = float(timeout_raw)
        except (TypeError, ValueError):
            timeout = 20.0

        if self.KEYS["password"] in data:
            self._drop_keys([self.KEYS["password"]])

        settings = ConnectionSettings(
            api_url=str(data.get(self.KEYS["api_url"], "") or ""),
            api_token=str(data.get(self.KEYS["api_token"], "") or ""),
            timeout=timeout,
            username=str(data.get(self.KEYS["username"], "") or ""),
            password="",
            save_session=True,
        )
        return settings.normalized()

    def save(self, settings: ConnectionSettings) -> None:
        """Сохраняет сессию целиком или очищает её, если флаг выключен."""
        normalized = settings.normalized()
        if not normalized.save_session:
            self.clear()
            return

        data = {
            self.KEYS["api_url"]: normalized.api_url,
            self.KEYS["api_token"]: normalized.api_token,
            self.KEYS["timeout"]: normalized.timeout,
            self.KEYS["username"]: normalized.username,
            self.KEYS["save_session"]: True,
        }
        self._write_all(data)

    def clear(self) -> None:
        """Удаляет сохранённые данные сессии из client_storage и JSON-файла."""
        storage = getattr(self.page, "client_storage", None)
        if storage is not None:
            try:
                remover = getattr(storage, "remove", None)
                for key in self.KEYS.values():
                    if remover is not None:
                        remover(key)
                    else:
                        storage.set(key, "")
                return
            except Exception:
                pass

        try:
            if self._fallback_path.exists():
                self._fallback_path.unlink()
        except Exception:
            pass

    def _read_all(self) -> dict:
        """Читает все ключи из client_storage или резервного JSON-файла."""
        # 1) Пытаемся client_storage (если доступен в этой версии Flet)
        storage = getattr(self.page, "client_storage", None)
        if storage is not None:
            try:
                data = {}
                for key in self.KEYS.values():
                    value = storage.get(key)
                    if value is not None:
                        data[key] = value
                if data:
                    return data
            except Exception:
                pass

        # 2) Fallback: JSON-файл
        try:
            if self._fallback_path.exists():
                return json.loads(self._fallback_path.read_text(encoding="utf-8"))
        except Exception:
            pass
        return {}

    def _drop_keys(self, keys: list[str]) -> None:
        """Удаляет указанные ключи из client_storage и резервного JSON-файла."""
        storage = getattr(self.page, "client_storage", None)
        if storage is not None:
            try:
                remover = getattr(storage, "remove", None)
                for key in keys:
                    if remover is not None:
                        remover(key)
                    else:
                        storage.set(key, "")
                return
            except Exception:
                pass

        try:
            if self._fallback_path.exists():
                data = json.loads(self._fallback_path.read_text(encoding="utf-8"))
                for key in keys:
                    data.pop(key, None)
                self._fallback_path.write_text(
                    json.dumps(data, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
        except Exception:
            pass

    def _write_all(self, data: dict) -> None:
        """Полностью заменяет сохранённые ключи в client_storage или JSON-файле."""
        # 1) Пытаемся client_storage
        storage = getattr(self.page, "client_storage", None)
        if storage is not None:
            try:
                self._drop_keys([key for key in self.KEYS.values() if key not in data])
                for key, value in data.items():
                    storage.set(key, value)
                return
            except Exception:
                pass

        # 2) Fallback: JSON-файл
        self._fallback_path.parent.mkdir(parents=True, exist_ok=True)
        self._fallback_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )