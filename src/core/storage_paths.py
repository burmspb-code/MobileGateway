"""Папки приложения: корень задаётся проектом, модули регистрируют свои папки."""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
from pathlib import Path

APP_FOLDER = "MobileGateway"
"""Имя корневой папки приложения в хранилище."""

SERVICE_LOGS_FOLDER = ".logs"
"""Скрытая папка служебных логов внутри папки приложения."""

PUSH_DB_FOLDER = ".push_db"
"""Скрытая папка SQLite-истории уведомлений, сохраняемая при переустановке."""

KINDS = frozenset({"video", "photo", "logs", "events"})
"""Типы данных, которые модуль может зарегистрировать."""

RESERVED_NAMES = frozenset({"app", "tmp"})
"""Имена, зарезервированные за приложением."""

_MODULE_ID = re.compile(r"^[a-z0-9_-]{1,32}$")
"""Допустимая маска идентификатора модуля."""

_EXTERNAL_STORAGE_ENV = "EXTERNAL_STORAGE"
_PRIVATE_STORAGE_ENV = "FLET_APP_STORAGE_DATA"
_DEFAULT_PUBLIC_ROOT = "/storage/emulated/0"
_PUBLIC_MARKER = ".mobilegateway_installed"
"""Скрытый маркер в публичном хранилище, переживающий удаление приложения."""
_PRIVATE_MARKER = "install_id.json"
"""Маркер в приватном хранилище, удаляемый вместе с приложением."""
_PACKAGE_NAMES = ("ru.mib.mobilegateway", "com.flet.mobilegateway")
"""Возможные package name сборки для каталога Android/data."""

_STORAGE_ROOT_FILE = "storage_root.json"
"""Маркер зафиксированного корня в приватном хранилище."""
_CANDIDATE_KEYS = ("public", "android_data", "android_data_legacy", "private")
"""Устойчивые идентификаторы кандидатов хранилища."""

_registered: dict[str, tuple[str, ...]] = {}
"""Зарегистрированные модули и нужные им типы данных."""

_root: Path | None = None
"""Фактический корень, выбранный при создании папок."""

_fresh_install: bool = False
"""Признак первого запуска после установки."""


def public_root() -> Path:
    """Возвращает корень публичного хранилища Android."""
    return Path(os.getenv(_EXTERNAL_STORAGE_ENV) or _DEFAULT_PUBLIC_ROOT)


def private_root() -> Path:
    """Возвращает резервный корень внутри приватного хранилища приложения."""
    return Path(os.getenv(_PRIVATE_STORAGE_ENV) or ".")


def _read_install_id(path: Path) -> str | None:
    """Читает идентификатор установки из маркера."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    value = data.get("id") if isinstance(data, dict) else None
    return value if isinstance(value, str) and value else None


def _write_install_id(path: Path, install_id: str) -> None:
    """Записывает идентификатор установки в маркер."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"id": install_id}), encoding="utf-8")
    except OSError:
        pass


def _read_root_choice() -> str | None:
    """Читает зафиксированный выбор корня из приватного маркера."""
    try:
        data = json.loads(
            (private_root() / _STORAGE_ROOT_FILE).read_text(encoding="utf-8")
        )
    except (OSError, ValueError):
        return None
    key = data.get("key") if isinstance(data, dict) else None
    return key if key in _CANDIDATE_KEYS else None


def _write_root_choice(key: str) -> None:
    """Записывает зафиксированный выбор корня."""
    try:
        marker = private_root() / _STORAGE_ROOT_FILE
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(json.dumps({"key": key}), encoding="utf-8")
    except OSError:
        pass


def _clear_root_choice() -> None:
    """Сбрасывает выбор корня, заставляя приложение проверить хранилище заново."""
    (private_root() / _STORAGE_ROOT_FILE).unlink(missing_ok=True)


def _handle_reinstall_cleanup() -> None:
    """Удаляет старую папку приложения после переустановки APK."""
    global _fresh_install
    public_marker = public_root() / _PUBLIC_MARKER
    private_marker = private_root() / _PRIVATE_MARKER
    private_id = _read_install_id(private_marker)
    public_id = _read_install_id(public_marker)
    _fresh_install = private_id is None
    reinstalled = private_id is None and public_id is not None
    if reinstalled:
        old_folder = public_root() / APP_FOLDER
        try:
            for child in old_folder.iterdir():
                if child.name == PUSH_DB_FOLDER:
                    continue
                if child.is_dir():
                    shutil.rmtree(child, ignore_errors=True)
                else:
                    child.unlink(missing_ok=True)
        except OSError:
            pass
    install_id = (
        secrets.token_hex(8)
        if reinstalled
        else (private_id or public_id or secrets.token_hex(8))
    )
    _write_install_id(private_marker, install_id)
    _write_install_id(public_marker, install_id)


def _candidates() -> tuple[tuple[str, Path], ...]:
    """Возвращает корни хранилища с устойчивыми ключами в порядке предпочтения."""
    external = public_root() / "Android" / "data"
    return (
        ("public", public_root()),
        ("android_data", external / _PACKAGE_NAMES[0] / "files"),
        ("android_data_legacy", external / _PACKAGE_NAMES[1] / "files"),
        ("private", private_root()),
    )


def _candidate_roots() -> tuple[Path, ...]:
    """Возвращает корни хранилища в порядке предпочтения."""
    return tuple(path for _, path in _candidates())


def _relative(module_id: str, kind: str) -> str:
    """Возвращает путь вида MobileGateway/<модуль>/<тип>."""
    return f"{APP_FOLDER}/{module_id}/{kind}"


def _select_root(relatives: tuple[str, ...]) -> tuple[str, Path]:
    """Создаёт папки в первом доступном корне и фиксирует выбор."""
    failures = 0
    for key, candidate in _candidates():
        try:
            for relative in relatives:
                (candidate / relative).mkdir(parents=True, exist_ok=True)
            _write_root_choice(key)
            return key, candidate
        except OSError:
            failures += 1
    raise OSError(f"Не удалось создать папки ни в одном из {failures} корней")


def _ensure_in_root(relatives: tuple[str, ...]) -> Path:
    """Создаёт папки в зафиксированном корне, при ошибке выбирает новый."""
    global _root
    base = root()
    try:
        for relative in relatives:
            (base / relative).mkdir(parents=True, exist_ok=True)
        return base
    except OSError:
        _, _root = _select_root(relatives)
        return _root


def push_db_dir() -> Path:
    """Возвращает папку базы истории уведомлений в рабочей директории."""
    path = selected_directory() / PUSH_DB_FOLDER
    path.mkdir(parents=True, exist_ok=True)
    return path


def service_logs_dir() -> Path:
    """Возвращает скрытую папку логов в зафиксированном корне."""
    _ensure_in_root((f"{APP_FOLDER}/{SERVICE_LOGS_FOLDER}",))
    return root() / APP_FOLDER / SERVICE_LOGS_FOLDER


def ensure_base_dirs() -> Path:
    """Создаёт базовые папки в зафиксированном корне или выбирает его заново."""
    global _root
    _handle_reinstall_cleanup()
    key = _read_root_choice()
    if key is not None:
        base = next(
            (path for candidate, path in _candidates() if candidate == key), None
        )
        if base is not None:
            try:
                (base / APP_FOLDER).mkdir(parents=True, exist_ok=True)
                _root = base
                return _root
            except OSError:
                _clear_root_choice()
    _, _root = _select_root((APP_FOLDER,))
    return _root


def root_choice() -> str | None:
    """Возвращает ключ зафиксированного корня."""
    return _read_root_choice()


def is_fresh_install() -> bool:
    """Сообщает, что это первый запуск после установки."""
    return _fresh_install


def using_system_directory() -> bool:
    """Сообщает, что приложение работает с запасным системным каталогом."""
    return _read_root_choice() not in (None, "public")


def selected_directory() -> Path:
    """Возвращает путь к папке приложения в выбранном корне."""
    return root() / APP_FOLDER


def root() -> Path:
    """Возвращает корень папок, создав базовые папки при первом обращении."""
    return _root if _root is not None else ensure_base_dirs()


def register(module_id: str, kinds: tuple[str, ...]) -> Path:
    """Регистрирует модуль, создаёт его папки и возвращает корень приложения."""
    global _root
    if not _MODULE_ID.fullmatch(module_id) or module_id in RESERVED_NAMES:
        raise ValueError(f"Недопустимый идентификатор модуля: {module_id}")
    unique = tuple(dict.fromkeys(kinds))
    if not unique or not set(unique) <= KINDS:
        raise ValueError(f"Недопустимые типы данных модуля {module_id}: {kinds}")
    relatives = tuple(_relative(module_id, kind) for kind in unique)
    _ensure_in_root(relatives)
    _registered[module_id] = unique
    return _root


def path(module_id: str, kind: str) -> Path:
    """Возвращает абсолютный путь к папке зарегистрированного модуля."""
    if module_id not in _registered:
        raise ValueError(f"Модуль не зарегистрирован: {module_id}")
    if kind not in _registered[module_id]:
        raise ValueError(f"Модуль {module_id} не хранит данные типа {kind}")
    return root() / _relative(module_id, kind)


def unregister(module_id: str, keep_data: bool = True) -> None:
    """Снимает регистрацию модуля, по умолчанию сохраняя его файлы."""
    kinds = _registered.pop(module_id, None)
    if kinds is None or keep_data:
        return
    for kind in kinds:
        shutil.rmtree(root() / _relative(module_id, kind), ignore_errors=True)


def registered_modules() -> tuple[str, ...]:
    """Возвращает идентификаторы зарегистрированных модулей."""
    return tuple(_registered)


def app_folder_exists() -> bool:
    """Проверяет наличие папки приложения, не создавая её."""
    return any(
        (candidate / APP_FOLDER).exists() for candidate in _candidate_roots()
    )


def delete_app_folder() -> tuple[Path, int, int]:
    """Удаляет папку приложения, возвращая путь, счётчики удалений и ошибок."""
    global _root
    target = public_root() / APP_FOLDER
    deleted = 0
    errors = 0
    for candidate in _candidate_roots():
        folder = candidate / APP_FOLDER
        if not folder.exists():
            continue
        for current, dirs, files in os.walk(folder, topdown=False):
            for name in files:
                try:
                    (Path(current) / name).unlink()
                    deleted += 1
                except OSError:
                    errors += 1
            for name in dirs:
                try:
                    (Path(current) / name).rmdir()
                except OSError:
                    errors += 1
        try:
            folder.rmdir()
        except OSError:
            errors += 1
    _registered.clear()
    _clear_root_choice()
    _root = None
    return target, deleted, errors


def reset() -> None:
    """Сбрасывает реестр и корень — для тестов и перезапуска приложения."""
    global _root, _fresh_install
    _registered.clear()
    _root = None
    _fresh_install = False
