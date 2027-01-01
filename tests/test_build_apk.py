"""Тесты проверки однокомандной сборки APK."""

import re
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
    assert '"background"' in first
    assert "moveTaskToBack(true)" in first
    assert '"startForeground"' in first
    assert '"stopForeground"' in first
    assert '"requestNotificationPermission"' in first
    assert '"requestNotificationPermissionOnce"' in first
    assert '"openNotificationSettings"' in first
    assert '"permissionAsked"' in first
    assert "setShowBadge(true)" in first
    assert "enableLights(true)" in first
    assert "setLightColor(android.graphics.Color.WHITE)" in first
    assert "setVibrationPattern(longArrayOf(0, 250, 150, 250))" in first
    assert "lockscreenVisibility = Notification.VISIBILITY_PUBLIC" in first
    assert "Settings.ACTION_APP_NOTIFICATION_SETTINGS" in first
    assert '"setNotificationOptions"' in first
    assert '"getNotificationDiagnostics"' in first
    assert '"mg_vibration"' in first
    assert '"asked"' in first
    assert "NotificationManagerCompat.from(this).areNotificationsEnabled()" in first
    assert "class MgForegroundService : Service()" in first
    assert "NotificationManager.IMPORTANCE_HIGH" in first
    assert "Notification.VISIBILITY_PUBLIC" in first
    assert "NotificationManager.IMPORTANCE_NONE" in first
    assert "manager.deleteNotificationChannel(CHANNEL_ID)" in first
    assert "setShowBadge(false)" in first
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


def test_patch_flet_video_orientation_keeps_portrait_fullscreen(monkeypatch, tmp_path):
    """Патч заменяет принудительный ландшафт полноэкранного режима на портрет."""
    source = tmp_path / "video.dart"
    original = (
        "import 'package:flet/flet.dart';\n"
        "import 'package:media_kit_video/media_kit_video.dart';\n"
        "  Future<void> _handleEnterFullscreen() async {\n"
        '    widget.control.triggerEvent("enter_fullscreen");\n'
        "    await defaultEnterNativeFullscreen();\n"
        "  }\n"
        "  Future<void> _handleExitFullscreen() async {\n"
        '    widget.control.triggerEvent("exit_fullscreen");\n'
        "    await defaultExitNativeFullscreen();\n"
        "  }\n"
    )
    source.write_text(original, encoding="utf-8")
    monkeypatch.setattr(prepare_push, "FLET_VIDEO_DART", source)

    prepare_push.patch_flet_video_orientation()
    patched = source.read_text(encoding="utf-8")
    assert "import 'package:flutter/services.dart';" in patched
    assert "DeviceOrientation.portraitUp" in patched
    assert "defaultEnterNativeFullscreen()" not in patched
    assert "defaultExitNativeFullscreen()" in patched

    prepare_push.patch_flet_video_orientation()
    assert source.read_text(encoding="utf-8") == patched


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


def test_patch_manifest_adds_foreground_service(monkeypatch, tmp_path):
    """Манифест получает разрешения и сервис фоновых уведомлений идемпотентно."""
    manifest = tmp_path / "AndroidManifest.xml"
    manifest.write_text(
        '<manifest xmlns:android="http://schemas.android.com/apk/res/android">\n'
        '    <application android:label="MobileGateway">\n'
        "    </application>\n"
        "</manifest>\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(prepare_push, "MANIFEST", manifest)

    prepare_push.patch_manifest("project-1")
    first = manifest.read_text(encoding="utf-8")
    assert 'android:name="android.permission.FOREGROUND_SERVICE"' in first
    assert 'android:name=".MgForegroundService"' in first
    assert 'android:foregroundServiceType="dataSync"' in first
    assert 'android:name="ru.rustore.sdk.pushclient.project_id"' in first
    assert (
        'android:name="ru.rustore.sdk.pushclient.default_notification_channel_id"'
        ' android:value="mg_notifications"'
    ) in first

    prepare_push.patch_manifest("project-1")
    assert manifest.read_text(encoding="utf-8") == first


def test_dart_templates_forward_background_notifications():
    """Dart-сервисы пробрасывают FGS, разрешение и настройки каналов без костылей."""
    settings = (Path(__file__).resolve().parent.parent / "scripts/app_settings_service.dart.tpl").read_text(
        encoding="utf-8"
    )
    push = (Path(__file__).resolve().parent.parent / "scripts/rustore_push_service.dart.tpl").read_text(
        encoding="utf-8"
    )
    for method in (
        "startForeground",
        "stopForeground",
        "hasNotificationPermission",
        "requestNotificationPermission",
        "requestNotificationPermissionOnce",
        "openNotificationSettings",
        "setNotificationOptions",
        "getNotificationDiagnostics",
    ):
        assert f"case '{method}':" in settings
    assert "_showDataNotification" not in push
    assert "'showNotification'" not in push
    assert "opened: true" in push
    assert "message.notification?.title" in push
    assert "MgPushDart" not in push


def test_app_settings_methods_match_dart_and_kotlin():
    """Каждый метод Python AppSettings есть в Dart-сервисе и Kotlin-патче."""
    root = Path(__file__).resolve().parent.parent
    python = (root / "src/core/app_settings.py").read_text(encoding="utf-8")
    dart = (root / "scripts/app_settings_service.dart.tpl").read_text(encoding="utf-8")
    kotlin = (root / "scripts/prepare_push.py").read_text(encoding="utf-8")
    methods = re.findall(r'_invoke_method\(\s*"([^"]+)"', python)
    assert methods
    for method in methods:
        assert f"case '{method}':" in dart, method
    native_methods = re.findall(r"_channel\.invokeMethod\('([^']+)'", dart)
    assert native_methods
    for method in native_methods:
        assert f'"{method}"' in kotlin, method
