"""Проверяет, что сборка APK готова к работе с RuStore Push."""

from __future__ import annotations

import json
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

FLUTTER = ROOT / "build/flutter"
APK = ROOT / "build/apk/mobilegateway.apk"
CONFIG = ROOT / "rustore_local.json"
META_NAME = "ru.rustore.sdk.pushclient.project_id"

failures: list[str] = []


def check(condition: bool, message: str) -> None:
    """Отмечает результат проверки."""
    print(f"{'OK  ' if condition else 'FAIL'} {message}")
    if not condition:
        failures.append(message)


def main() -> None:
    """Проверяет конфигурацию, код и артефакт сборки."""
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    flet_cfg = pyproject.get("tool", {}).get("flet", {})
    check(
        flet_cfg.get("bundle_id") == "ru.mib.mobilegateway",
        "bundle_id соответствует приложению в RuStore",
    )

    deps = (
        pyproject.get("tool", {})
        .get("flet", {})
        .get("flutter", {})
        .get("pubspec", {})
        .get("dependencies", {})
    )
    check("flutter_rustore_push" in deps, "подключён flutter_rustore_push")
    check("mobile_scanner" in deps, "подключён mobile_scanner")
    permissions = (
        flet_cfg.get("android", {}).get("permission", {})
    )
    check(
        "android.permission.CAMERA" in permissions,
        "разрешение камеры для QR-сканера объявлено",
    )

    check(CONFIG.is_file(), "локальный rustore_local.json существует")
    project_id = ""
    if CONFIG.is_file():
        project_id = str(json.loads(CONFIG.read_text(encoding="utf-8")).get("project_id", ""))
        check(
            project_id not in ("", "YOUR_PROJECT_ID_FROM_RUSTORE_CONSOLE"),
            "Project ID заполнен",
        )

    pubspec = (FLUTTER / "pubspec.yaml").read_text(encoding="utf-8")
    check("flutter_rustore_push:" in pubspec, "pubspec.yaml содержит плагин RuStore")
    check("mobile_scanner:" in pubspec, "pubspec.yaml содержит mobile_scanner")

    manifest = FLUTTER / "android/app/src/main/AndroidManifest.xml"
    if manifest.is_file():
        check(
            f'android:name="{META_NAME}"' in manifest.read_text(encoding="utf-8")
            and project_id in manifest.read_text(encoding="utf-8"),
            "Project ID записан в AndroidManifest",
        )

    generated = FLUTTER / "lib/flet_generated.dart"
    if generated.is_file():
        generated_text = generated.read_text(encoding="utf-8")
        check(
            "rustore_push.Extension()" in generated_text,
            "расширение RuStore Push зарегистрировано",
        )
        check(
            "qr_scanner.Extension()" in generated_text,
            "расширение QR-сканера зарегистрировано",
        )
    else:
        check(False, "flet_generated.dart существует")

    gradle = FLUTTER / "android/app/build.gradle.kts"
    if gradle.is_file():
        check(
            'applicationId = "ru.mib.mobilegateway"'
            in gradle.read_text(encoding="utf-8"),
            "applicationId в Gradle совпадает с RuStore",
        )

    activity = FLUTTER / "android/app/src/main/kotlin/ru/mib/mobilegateway/MainActivity.kt"
    if activity.is_file():
        source = activity.read_text(encoding="utf-8")
        check('"requestNotificationPermissionOnce"' in source, "однократный запрос разрешения есть")
        check('"openNotificationSettings"' in source, "переход в настройки уведомлений есть")
        check('"permissionAsked"' in source, "флаг однократного запроса сохранён")
        for flag in (
            "NotificationManager.IMPORTANCE_HIGH",
            "setShowBadge(true)",
            "lockscreenVisibility = Notification.VISIBILITY_PUBLIC",
            "setSound(",
            "enableVibration(true)",
            "setVibrationPattern(",
            "enableLights(true)",
            "setLightColor(",
        ):
            check(flag in source, f"канал уведомлений включает {flag}")

    check(APK.is_file(), "APK собран")
    if APK.is_file():
        print(f"      APK: {APK.stat().st_size / 1024 / 1024:.1f} МБ")

    try:
        from flet.controls.control_event import get_event_field_type

        from src.core.push import Push, PushErrorEvent, PushMessageEvent

        service = Push()
        expected = {
            "on_message": PushMessageEvent,
            "on_error": PushErrorEvent,
        }
        check(
            all(
                get_event_field_type(service, field) is event_type
                for field, event_type in expected.items()
            ),
            "типы событий Flet разбираются корректно",
        )

        from src.core.qr_scanner import QrDetectedEvent, QrScanner

        check(
            get_event_field_type(QrScanner(), "on_detected") is QrDetectedEvent,
            "тип события QrScanner разбирается корректно",
        )
    except Exception as error:
        check(False, f"типы событий Flet: {error}")

    if failures:
        print(f"\nПровалено проверок: {len(failures)}")
        sys.exit(1)
    print("\nВсе проверки пройдены.")


if __name__ == "__main__":
    main()
