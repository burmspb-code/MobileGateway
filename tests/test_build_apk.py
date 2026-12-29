"""Тесты проверки однокомандной сборки APK."""

import tomllib
from pathlib import Path

import pytest

from scripts import build_apk, prepare_push


def test_android_backup_is_disabled():
    """Автоbackup выключен: старые данные не вернутся после переустановки."""
    pyproject = Path(__file__).resolve().parent.parent / "pyproject.toml"
    config = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    assert config["tool"]["flet"]["android"]["manifest_application"]["allowBackup"] is False


def test_patch_main_activity_adds_permission_methods(monkeypatch, tmp_path):
    """Kotlin-патч добавляет проверку и запрос разрешения идемпотентно."""
    activity = tmp_path / "MainActivity.kt"
    activity.write_text(
        "package ru.mib.mobilegateway\n\n"
        "import io.flutter.embedding.android.FlutterFragmentActivity\n\n"
        "class MainActivity : FlutterFragmentActivity()\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(prepare_push, "MAIN_ACTIVITY", activity)

    prepare_push.patch_main_activity()
    first = activity.read_text(encoding="utf-8")
    assert '"hasPermission"' in first
    assert '"requestPermission"' in first
    assert "onRequestPermissionsResult" in first

    prepare_push.patch_main_activity()
    assert activity.read_text(encoding="utf-8") == first


def test_patch_main_activity_repairs_stale_kotlin(monkeypatch, tmp_path):
    """Уже пропатченный, но устаревший MainActivity перезаписывается целиком."""
    activity = tmp_path / "MainActivity.kt"
    activity.write_text(
        'package ru.mib.mobilegateway\n'
        '"requestPermission"\n'
        'class MainActivity : FlutterFragmentActivity()\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(prepare_push, "MAIN_ACTIVITY", activity)

    prepare_push.patch_main_activity()
    patched = activity.read_text(encoding="utf-8")
    assert '"ru.mib.mobilegateway/devicekeys"' in patched
    assert '"ru.mib.mobilegateway/clipboard"' in patched
    assert '"ru.mib.mobilegateway/codecs"' in patched
    assert "MediaCodecList" in patched
    assert "codec_probe.Extension()" in build_apk.EXPECTED_EXTENSIONS


def test_prepare_push_registers_codec_probe(monkeypatch, tmp_path):
    """Подготовка сборки добавляет Dart-сервис кодеков и регистрирует расширение."""
    flutter = tmp_path / "flutter"
    (flutter / "lib").mkdir(parents=True)
    generated = flutter / "lib" / "flet_generated.dart"
    generated.write_text(
        "import 'package:flet/flet.dart';\n"
        "List<FletExtension> extensions = [\n"
        "];\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(prepare_push, "FLUTTER", flutter)
    monkeypatch.setattr(prepare_push, "GENERATED", generated)

    prepare_push.write_dart()
    prepare_push.register_extension()

    assert (flutter / "lib" / "codec_probe_service.dart").is_file()
    assert "codec_probe.Extension()" in generated.read_text(encoding="utf-8")


def test_verify_requires_generated_file(monkeypatch, tmp_path):
    """Без сгенерированного проекта сборка не считается готовой."""
    monkeypatch.setattr(build_apk, "GENERATED", tmp_path / "flet_generated.dart")
    with pytest.raises(SystemExit):
        build_apk.verify()


def test_verify_requires_all_extensions(monkeypatch, tmp_path):
    """Отсутствие хотя бы одного расширения прерывает сборку."""
    generated = tmp_path / "flet_generated.dart"
    generated.write_text(build_apk.EXPECTED_EXTENSIONS[0], encoding="utf-8")
    monkeypatch.setattr(build_apk, "GENERATED", generated)
    with pytest.raises(SystemExit):
        build_apk.verify()


def test_verify_accepts_registered_extensions(monkeypatch, tmp_path):
    """Все расширения зарегистрированы — проверка проходит."""
    generated = tmp_path / "flet_generated.dart"
    generated.write_text(
        "\n".join(build_apk.EXPECTED_EXTENSIONS), encoding="utf-8"
    )
    monkeypatch.setattr(build_apk, "GENERATED", generated)
    build_apk.verify()
