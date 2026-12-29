"""Тесты служебного логирования."""

import asyncio
import logging

import httpx

from src.core import app_log, storage_paths
from src.core.api_client import ApiClient, _safe_url
from src.core.app_log import (
    FILE_NAME,
    LOGGER,
    LOGGER_NAME,
    MAX_BYTES,
    HumanFormatter,
    SingleFileHandler,
    safe_url,
)
from src.core.config import ConnectionSettings


def test_log_writes_to_hidden_folder_and_redacts(tmp_path):
    """Лог пишется в скрытую папку и маскирует секретные значения."""
    LOGGER.log(
        "test_event",
        api_token="secret-token",
        details={"topic": "secret-topic", "ok": True},
    )

    folder = tmp_path / "MobileGateway" / storage_paths.SERVICE_LOGS_FOLDER
    assert (folder / FILE_NAME).is_file()
    text = LOGGER.content()
    assert "test_event" in text
    assert "***" in text
    assert "secret-token" not in text
    assert "secret-topic" not in text


def test_uses_standard_logging():
    """Логирование построено на стандартном логгере с кастомным обработчиком."""
    assert LOGGER._logger.name == LOGGER_NAME
    assert isinstance(logging.getLogger(LOGGER_NAME), logging.Logger)
    assert any(isinstance(h, SingleFileHandler) for h in LOGGER._logger.handlers)
    assert isinstance(LOGGER._logger.handlers[0].formatter, HumanFormatter)


def test_log_is_human_readable():
    """Запись содержит уровень и детали в виде `ключ=значение`."""
    LOGGER.debug("readable_event", module="camera", count=2)
    line = [
        row for row in LOGGER.content().splitlines() if "readable_event" in row
    ][-1]
    assert "DEBUG" in line
    assert "module=camera" in line
    assert "count=2" in line
    assert "{" not in line


def test_debug_logging_can_be_disabled(monkeypatch):
    """Отладочные записи пишутся только при включённом флаге."""
    LOGGER.debug("debug_event")
    assert "debug_event" in LOGGER.content()

    monkeypatch.setattr(app_log, "DEBUG_LOGGING", False)
    LOGGER.debug("hidden_event")
    assert "hidden_event" not in LOGGER.content()


def test_safe_url_drops_query():
    """Из URL убирается query-часть с токенами."""
    url = "https://example.test/api/mib/camera/events/1/clip.mp4?token=secret"
    assert _safe_url(url) == "https://example.test/api/mib/camera/events/1/clip.mp4"
    assert safe_url(url) == _safe_url(url)


def test_api_requests_are_logged():
    """Каждый API-запрос попадает в отладочный лог без секретов."""
    def handler(request: httpx.Request) -> httpx.Response:
        """Возвращает успешный фиктивный ответ."""
        return httpx.Response(200, json={"ok": True}, request=request)

    client = ApiClient(transport=httpx.MockTransport(handler))
    settings = ConnectionSettings(api_url="https://example.test", api_token="token")
    asyncio.run(client.get_core_status(settings))

    text = LOGGER.content()
    assert "api_response" in text
    assert "token=secret" not in text


def test_log_file_is_cleared_at_limit(tmp_path):
    """При превышении лимита файл очищается и запись идёт с начала."""
    for index in range(200):
        LOGGER.log("mass", data=f"{index}:" + "x" * 8000)

    path = (
        tmp_path
        / "MobileGateway"
        / storage_paths.SERVICE_LOGS_FOLDER
        / FILE_NAME
    )
    assert path.is_file()
    assert path.stat().st_size <= MAX_BYTES
    assert LOGGER.content().count("\n") < 200
