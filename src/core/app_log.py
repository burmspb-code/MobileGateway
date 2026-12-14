"""Служебное логирование в скрытой папке приложения."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from src.core import storage_paths

FILE_PREFIX = "app_"
"""Префикс файлов логов."""

MAX_FILES = 5
"""Сколько файлов логов хранится."""

MAX_BYTES = 512 * 1024
"""Максимальный размер одного файла лога."""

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
    """Пишет вращающийся JSONL-лог в скрытую папку приложения."""

    def _file(self, index: int) -> Path:
        """Возвращает путь к файлу лога по номеру (1 — самый свежий)."""
        return storage_paths.service_logs_dir() / f"{FILE_PREFIX}{index}.jsonl"

    def _current(self) -> Path:
        """Возвращает текущий файл записи."""
        return self._file(1)

    def _rotate(self) -> None:
        """Сдвигает файлы логов и удаляет самый старый."""
        self._file(MAX_FILES).unlink(missing_ok=True)
        for index in range(MAX_FILES - 1, 0, -1):
            source = self._file(index)
            if source.exists():
                source.replace(self._file(index + 1))

    def log(self, event: str, level: str = "INFO", **details: object) -> None:
        """Добавляет запись в лог, не роняя приложение при ошибке записи."""
        entry = {
            "time": datetime.now(UTC).isoformat(),
            "level": level,
            "event": event,
            "details": _redact(details),
        }
        line = json.dumps(entry, ensure_ascii=False) + "\n"
        try:
            target = self._current()
            if target.exists() and target.stat().st_size + len(line.encode()) > MAX_BYTES:
                self._rotate()
                target = self._current()
            with target.open("a", encoding="utf-8") as stream:
                stream.write(line)
        except OSError:
            pass

    def files(self) -> list[str]:
        """Возвращает имена доступных файлов логов от свежего к старому."""
        try:
            folder = storage_paths.service_logs_dir()
            names = [p.name for p in folder.glob(f"{FILE_PREFIX}*.jsonl")]
        except OSError:
            return []
        return sorted(
            names,
            key=lambda name: int(name.removeprefix(FILE_PREFIX).removesuffix(".jsonl")),
            reverse=True,
        )

    def read(self, name: str) -> str:
        """Читает содержимое одного файла лога."""
        if Path(name).name != name or not name.startswith(FILE_PREFIX):
            return ""
        try:
            return (storage_paths.service_logs_dir() / name).read_text(
                encoding="utf-8"
            )
        except OSError:
            return ""


LOGGER = AppLogger()
"""Общий логгер приложения."""
