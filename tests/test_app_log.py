"""Тесты служебного логирования."""

from src.core import storage_paths
from src.core.app_log import FILE_PREFIX, LOGGER, MAX_BYTES, MAX_FILES


def test_log_writes_to_hidden_folder_and_redacts(tmp_path):
    """Лог пишется в скрытую папку и маскирует секретные значения."""
    LOGGER.log(
        "test_event",
        api_token="secret-token",
        details={"topic": "secret-topic", "ok": True},
    )

    files = LOGGER.files()
    assert files
    assert (tmp_path / "MobileGateway" / storage_paths.SERVICE_LOGS_FOLDER).is_dir()
    text = LOGGER.read(files[0])
    assert "test_event" in text
    assert "***" in text
    assert "secret-token" not in text
    assert "secret-topic" not in text


def test_log_rotation_limits_size(tmp_path):
    """Ротация ограничивает число файлов и общий объём логов."""
    for index in range(300):
        LOGGER.log("mass", data=f"{index}:" + "x" * 2000)

    folder = tmp_path / "MobileGateway" / storage_paths.SERVICE_LOGS_FOLDER
    files = LOGGER.files()
    assert 1 <= len(files) <= MAX_FILES
    total = sum((folder / name).stat().st_size for name in files)
    assert total <= MAX_FILES * MAX_BYTES
    assert files[0].startswith(FILE_PREFIX)


def test_log_rejects_foreign_file_name(tmp_path):
    """Чтение файла вне папки логов отклоняется."""
    assert LOGGER.read("../secret.txt") == ""
    assert LOGGER.read("other.jsonl") == ""
