"""Служебное логирование через стандартный модуль logging."""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from src.core import storage_paths

FILE_NAME = "app.jsonl"
"""Имя единственного файла лога."""

MAX_BYTES = 1024 * 1024
"""Максимальный размер файла лога — 1 МБ."""

DEBUG_LOGGING = True
"""Временный режим полного логирования — снять перед релизом."""

LOGGER_NAME = "mobilegateway"
"""Имя логгера стандартной библиотеки."""

def safe_url(url: str) -> str:
    """Убирает query-часть URL, где могут быть media/hls-токены."""
    parsed = urlsplit(url)
    if not parsed.scheme:
        return parsed.path
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path}"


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


class HumanFormatter(logging.Formatter):
    """Форматирует запись в читаемую строку с деталями `ключ=значение`."""

    def format(self, record: logging.LogRecord) -> str:
        """Собирает время, уровень, событие и детали в одну строку."""
        stamp = datetime.fromtimestamp(record.created).astimezone().strftime(
            "%d.%m %H:%M:%S"
        )
        details = _redact(getattr(record, "details", None) or {})
        parts = [f"{key}={_display(value)}" for key, value in details.items()]
        suffix = f": {', '.join(parts)}" if parts else ""
        return f"{stamp} {record.levelname:<7} {record.getMessage()}{suffix}"


def _display(value: object) -> str:
    """Превращает значение деталей в читаемый текст."""
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return str(value)


class SingleFileHandler(logging.Handler):
    """Пишет в один файл, очищая его при достижении лимита."""

    def _target(self) -> Path:
        """Возвращает путь к файлу в текущем корне хранилища."""
        return storage_paths.service_logs_dir() / FILE_NAME

    def emit(self, record: logging.LogRecord) -> None:
        """Записывает строку, откатываясь при ошибках доступа."""
        try:
            target = self._target()
            line = self.format(record) + "\n"
            if target.exists() and target.stat().st_size + len(line.encode()) > MAX_BYTES:
                target.write_text("", encoding="utf-8")
            with target.open("a", encoding="utf-8") as stream:
                stream.write(line)
        except Exception:
            self.handleError(record)

    def handleError(self, record: logging.LogRecord) -> None:
        """Гасит ошибки хранилища, не роняя приложение."""
        pass


class AppLogger:
    """Обёртка над стандартным логгером с API проекта."""

    def __init__(self):
        """Настраивает логгер и обработчик единственный раз."""
        self._logger = logging.getLogger(LOGGER_NAME)
        self._logger.propagate = False
        self._logger.setLevel(logging.DEBUG if DEBUG_LOGGING else logging.INFO)
        if not any(
            isinstance(handler, SingleFileHandler) for handler in self._logger.handlers
        ):
            handler = SingleFileHandler()
            handler.setFormatter(HumanFormatter())
            self._logger.addHandler(handler)

    def log(self, event: str, level: str = "INFO", **details: object) -> None:
        """Пишет событие с заданным уровнем."""
        number = getattr(logging, level.upper(), logging.INFO)
        self._logger.log(number, event, extra={"details": details})

    def debug(self, event: str, **details: object) -> None:
        """Пишет отладочное событие при включённом режиме."""
        if DEBUG_LOGGING:
            self._logger.debug(event, extra={"details": details})

    def content(self) -> str:
        """Возвращает содержимое лога для просмотра."""
        try:
            return self._target().read_text(encoding="utf-8")
        except OSError:
            return ""

    def _target(self) -> Path:
        """Возвращает путь к файлу лога."""
        return storage_paths.service_logs_dir() / FILE_NAME


LOGGER = AppLogger()
"""Общий логгер приложения."""
