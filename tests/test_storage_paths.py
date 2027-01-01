"""Тесты регистрации папок модулей."""

import shutil
from pathlib import Path

import pytest

from src.core import storage_paths
from src.core.channel_store import ChannelRecord, ChannelStore


@pytest.fixture(autouse=True)
def clean_storage(monkeypatch, tmp_path: Path):
    """Изолирует реестр папок и корень хранилища для каждого теста."""
    monkeypatch.setenv("EXTERNAL_STORAGE", str(tmp_path))
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(tmp_path / "private"))
    storage_paths.reset()
    yield
    storage_paths.reset()


def test_base_dirs_do_not_include_modules(tmp_path: Path):
    """При старте создаются только базовые папки приложения."""
    storage_paths.ensure_base_dirs()
    assert (tmp_path / "MobileGateway").is_dir()
    assert not (tmp_path / "MobileGateway" / "app").exists()
    assert not (tmp_path / "MobileGateway" / "tmp").exists()
    assert not (tmp_path / "MobileGateway" / "camera").exists()
    assert storage_paths.registered_modules() == ()


def test_register_creates_only_declared_dirs(tmp_path: Path):
    """Модуль получает только объявленные им типы папок."""
    storage_paths.register("camera", ("video", "photo", "logs", "events"))
    for kind in ("video", "photo", "logs", "events"):
        assert (tmp_path / "MobileGateway" / "camera" / kind).is_dir()
    assert not (tmp_path / "MobileGateway" / "app").exists()
    assert not (tmp_path / "MobileGateway" / "tmp").exists()
    assert storage_paths.path("camera", "video") == (
        tmp_path / "MobileGateway" / "camera" / "video"
    )


def test_register_rejects_bad_ids_and_kinds(tmp_path: Path):
    """Некорректные идентификаторы и типы данных отклоняются."""
    with pytest.raises(ValueError):
        storage_paths.register("../camera", ("video",))
    with pytest.raises(ValueError):
        storage_paths.register("app", ("logs",))
    with pytest.raises(ValueError):
        storage_paths.register("health", ("audio",))


def test_root_choice_is_sticky_until_folder_deleted(monkeypatch, tmp_path: Path):
    """Запасной корень используется при каждом запуске до удаления папки."""
    blocked = tmp_path / "blocked"
    blocked.write_text("", encoding="utf-8")
    monkeypatch.setenv("EXTERNAL_STORAGE", str(blocked))
    monkeypatch.setenv("FLET_APP_STORAGE_DATA", str(tmp_path / "private"))
    storage_paths.reset()

    assert storage_paths.ensure_base_dirs() == tmp_path / "private"
    assert storage_paths.using_system_directory()

    allowed = tmp_path / "allowed"
    allowed.mkdir()
    monkeypatch.setenv("EXTERNAL_STORAGE", str(allowed))
    storage_paths.reset()

    assert storage_paths.ensure_base_dirs() == tmp_path / "private"
    assert storage_paths.service_logs_dir().parent == (
        tmp_path / "private" / "MobileGateway"
    )

    storage_paths.delete_app_folder()
    storage_paths.reset()
    assert storage_paths.ensure_base_dirs() == allowed
    assert not storage_paths.using_system_directory()


def test_reinstall_cleans_old_folder(tmp_path: Path):
    """После переустановки старые файлы удаляются, новая папка создаётся."""
    old_folder = tmp_path / "MobileGateway"
    (old_folder / "camera").mkdir(parents=True)
    (old_folder / "camera" / "old.mp4").write_text("data", encoding="utf-8")
    marker = tmp_path / ".mobilegateway_installed"
    marker.write_text('{"id": "old-install"}', encoding="utf-8")

    storage_paths.ensure_base_dirs()

    assert not (old_folder / "camera").exists()
    assert old_folder.is_dir()
    assert "old-install" not in marker.read_text(encoding="utf-8")


def test_reinstall_keeps_push_db(tmp_path: Path):
    """После переустановки история уведомлений в .push_db сохраняется."""
    old_folder = tmp_path / "MobileGateway"
    db = old_folder / ".push_db" / "push_history.sqlite"
    db.parent.mkdir(parents=True)
    db.write_bytes(b"sqlite-history")
    (old_folder / "camera").mkdir(parents=True)
    (old_folder / "camera" / "old.mp4").write_text("data", encoding="utf-8")
    marker = tmp_path / ".mobilegateway_installed"
    marker.write_text('{"id": "old-install"}', encoding="utf-8")

    storage_paths.ensure_base_dirs()

    assert db.read_bytes() == b"sqlite-history"
    assert not (old_folder / "camera").exists()
    assert "old-install" not in marker.read_text(encoding="utf-8")


def test_reinstall_restores_subscription_and_history(tmp_path: Path):
    """После удаления и переустановки подписка и история восстанавливаются из .push_db."""
    storage_paths.ensure_base_dirs()
    store = ChannelStore()
    store.upsert(
        ChannelRecord(
            sender="Daily Journal", provider_id="daily_journal", topic="dj_old"
        )
    )
    store.add_message(
        "dj_old",
        {
            "topic": "dj_old",
            "task_id": "42",
            "type": "reminder",
            "title": "Напоминание",
        },
    )
    db = tmp_path / "MobileGateway" / ".push_db" / "push_history.sqlite"
    assert db.is_file()

    # Удаление приложения стирает приватные данные (новый device_id), но не .push_db
    shutil.rmtree(tmp_path / "private")
    storage_paths.reset()
    storage_paths.ensure_base_dirs()

    restored = ChannelStore()
    assert len(restored.active_channels()) == 1
    assert restored.active_channels()[0].topic == "dj_old"
    assert len(restored.history("dj_old")) == 1

    # При повторном подключении того же провайдера история переезжает на новый топик
    restored.upsert(
        ChannelRecord(
            sender="Daily Journal", provider_id="daily_journal", topic="dj_new"
        )
    )
    history = restored.history("dj_new")
    assert len(history) == 1
    assert history[0]["task_id"] == "42"
    assert history[0]["provider_id"] == "daily_journal"


def test_normal_launch_keeps_folder(tmp_path: Path):
    """Обычный запуск не удаляет пользовательские файлы."""
    storage_paths.ensure_base_dirs()
    user_file = tmp_path / "MobileGateway" / "note.txt"
    user_file.write_text("keep", encoding="utf-8")

    storage_paths.reset()
    storage_paths.ensure_base_dirs()

    assert user_file.is_file()


def test_delete_app_folder_removes_tree(tmp_path: Path):
    """Удаление папки приложения убирает все данные модулей."""
    storage_paths.register("camera", ("video", "logs"))
    (storage_paths.path("camera", "logs") / "event.jsonl").write_text(
        "{}", encoding="utf-8"
    )
    target, deleted, errors = storage_paths.delete_app_folder()
    assert target == tmp_path / "MobileGateway"
    assert deleted >= 1
    assert errors == 0
    assert not (tmp_path / "MobileGateway").exists()
    assert storage_paths.registered_modules() == ()


def test_unregister_keeps_data_by_default(tmp_path: Path):
    """Отключение модуля сохраняет файлы, явная очистка удаляет папки."""
    storage_paths.register("health", ("logs",))
    target = storage_paths.path("health", "logs")
    (target / "log.jsonl").write_text("{}", encoding="utf-8")
    storage_paths.unregister("health")
    assert (target / "log.jsonl").is_file()
    storage_paths.register("health", ("logs",))
    storage_paths.unregister("health", keep_data=False)
    assert not target.exists()
