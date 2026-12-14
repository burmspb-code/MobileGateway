"""Служебное логирование в скрытой папке приложения."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from src.core import storage_paths

FILE_NAME = "app.jsonl"
"""Имя единственного файла лога."""

DEBUG_LOGGING = True
"""Временный режим полного логирования — снять перед релизом."""

MAX_BYTES = 1024 * 1024
"""Максимальный размер файла лога — 1 МБ."""

_REDACTED_KEYS = frozenset(
    {
        "api_token",
        "access_token",
        "token",
        "password",
        "topic",
        "sender",
    }
)
"""Ключи, значения которых не пишутся в лог."""


def _redact(value: object) -> object:
    """Заменяет секретные значения на маску."""
    if isinstance(value, dict):
        return {
            key: "***" if key in _REDACTED_KEYS else _redact(item)
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_redact(item) for item in value]
    return value


class AppLogger:
    """Пишет один лог с ограниченным размером в скрытую папку."""

    def _file(self) -> Path:
        """Возвращает путь к файлу лога."""
        return storage_paths.service_logs_dir() / FILE_NAME

    def log(self, event: str, level: str = "INFO", **details: object) -> None:
        """Добавляет запись, очищая файл при достижении лимита."""
        entry = {
            "time": datetime.now(UTC).isoformat(),
            "level": level,
            "event": event,
            "details": _redact(details),
        }
        line = json.dumps(entry, ensure_ascii=False) + "\n"
        try:
            target = self._file()
            if target.exists() and target.stat().st_size + len(line.encode()) > MAX_BYTES:
                target.write_text("", encoding="utf-8")
            with target.open("a", encoding="utf-8") as stream:
                stream.write(line)
        except OSError:
            pass

    def debug(self, event: str, **details: object) -> None:
        """Пишет запись только при включённом отладочном режиме."""
        if DEBUG_LOGGING:
            self.log(event, level="DEBUG", **details)

    def content(self) -> str:
        """Возвращает всё содержимое лога для просмотра."""
        try:
            return self._file().read_text(encoding="utf-8")
        except OSError:
            return ""


LOGGER = AppLogger()
"""Общий логгер приложения."""
