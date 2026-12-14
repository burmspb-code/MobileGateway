"""Тесты служебного логирования."""

from src.core import storage_paths
from src.core.app_log import FILE_NAME, LOGGER, MAX_BYTES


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
