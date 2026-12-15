"""Подготавливает сгенерированный Flet-проект к сборке с RuStore Push."""

from __future__ import annotations

import json
import os
import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "rustore_local.json"
TEMPLATE = ROOT / "scripts/rustore_push_service.dart.tpl"
QR_TEMPLATE = ROOT / "scripts/qr_scanner_service.dart.tpl"
APP_SETTINGS_TEMPLATE = ROOT / "scripts/app_settings_service.dart.tpl"
FLUTTER = ROOT / "build/flutter"
MAIN_ACTIVITY = (
    FLUTTER
    / "android/app/src/main/kotlin/ru/mib/mobilegateway/MainActivity.kt"
)
SETTINGS_CHANNEL = "ru.mib.mobilegateway/settings"
GENERATED = FLUTTER / "lib/flet_generated.dart"
MANIFEST = FLUTTER / "android/app/src/main/AndroidManifest.xml"
META_NAME = "ru.rustore.sdk.pushclient.project_id"


def read_project_id() -> str:
    """Берёт Project ID из локального конфига или переменной окружения."""
    env = os.getenv("RUSTORE_PROJECT_ID")
    if env:
        return env
    if CONFIG.is_file():
        data = json.loads(CONFIG.read_text(encoding="utf-8"))
        value = str(data.get("project_id", "")).strip()
        if value:
            return value
    raise SystemExit(
        f"Нет Project ID. Заполните {CONFIG} по образцу rustore_local.json.example "
        "или задайте RUSTORE_PROJECT_ID"
    )


def write_dart() -> None:
    """Генерирует Dart-сервисы RuStore Push и сканера QR."""
    (FLUTTER / "lib/fcm_service.dart").unlink(missing_ok=True)
    (FLUTTER / "lib/clipboard_service.dart").unlink(missing_ok=True)
    (FLUTTER / "lib/rustore_push_service.dart").write_text(
        TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8"
    )
    (FLUTTER / "lib/qr_scanner_service.dart").write_text(
        QR_TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8"
    )
    (FLUTTER / "lib/app_settings_service.dart").write_text(
        APP_SETTINGS_TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8"
    )


def register_extension() -> None:
    """Регистрирует расширения push и QR, убирая старые FCM-строки."""
    if not GENERATED.is_file():
        return
    text = GENERATED.read_text(encoding="utf-8")
    text = re.sub(
        r"^import 'fcm_service.dart'.*\n|^  fcm_service\.Extension\(\),\n"
        r"|^import 'clipboard_service.dart'.*\n|^  clipboard\.Extension\(\),\n",
        "",
        text,
        flags=re.MULTILINE,
    )
    imports = {
        "import 'rustore_push_service.dart' as rustore_push;": "  rustore_push.Extension(),",
        "import 'qr_scanner_service.dart' as qr_scanner;": "  qr_scanner.Extension(),",
        "import 'app_settings_service.dart' as app_settings;": (
            "  app_settings.Extension(),"
        ),
    }
    for import_line, extension_line in imports.items():
        if import_line not in text:
            text = text.replace(
                "import 'package:flet/flet.dart';",
                "import 'package:flet/flet.dart';\n\n" + import_line,
                1,
            )
        if extension_line not in text:
            marker = "List<FletExtension> extensions = ["
            text = text.replace(marker, marker + "\n\n" + extension_line, 1)
    GENERATED.write_text(text, encoding="utf-8")


def patch_main_activity() -> None:
    """Добавляет нативный вызов настроек разрешений приложения."""
    if not MAIN_ACTIVITY.is_file():
        return
    text = MAIN_ACTIVITY.read_text(encoding="utf-8")
    if '"requestPermission"' in text:
        return
    imports = (
        "import android.Manifest\n"
        "import android.content.Intent\n"
        "import android.content.pm.PackageManager\n"
        "import android.net.Uri\n"
        "import android.provider.Settings\n"
        "import androidx.core.app.ActivityCompat\n"
        "import androidx.core.content.ContextCompat\n"
        "import io.flutter.embedding.engine.FlutterEngine\n"
        "import io.flutter.plugin.common.MethodChannel\n"
    )
    package_line = next(
        (line for line in text.splitlines() if line.startswith("package ")),
        "package ru.mib.mobilegateway",
    )
    body = (
        "class MainActivity : FlutterFragmentActivity() {\n"
        "    private var pendingPermissionResult: MethodChannel.Result? = null\n"
        "\n"
        "    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {\n"
        "        super.configureFlutterEngine(flutterEngine)\n"
        "        MethodChannel(\n"
        "            flutterEngine.dartExecutor.binaryMessenger,\n"
        f'            "{SETTINGS_CHANNEL}",\n'
        "        ).setMethodCallHandler { call, result ->\n"
        '            when (call.method) {\n'
        '                "open" -> {\n'
        "                    val intent = Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS)\n"
        '                    intent.data = Uri.parse("package:$packageName")\n'
        "                    intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)\n"
        "                    startActivity(intent)\n"
        "                    result.success(null)\n"
        "                }\n"
        '                "hasPermission" -> {\n'
        "                    val granted = ContextCompat.checkSelfPermission(\n"
        "                        this@MainActivity,\n"
        "                        Manifest.permission.WRITE_EXTERNAL_STORAGE,\n"
        "                    ) == PackageManager.PERMISSION_GRANTED\n"
        "                    result.success(granted)\n"
        "                }\n"
        '                "requestPermission" -> {\n'
        "                    val granted = ContextCompat.checkSelfPermission(\n"
        "                        this@MainActivity,\n"
        "                        Manifest.permission.WRITE_EXTERNAL_STORAGE,\n"
        "                    ) == PackageManager.PERMISSION_GRANTED\n"
        "                    if (granted) {\n"
        "                        result.success(true)\n"
        "                    } else {\n"
        "                        pendingPermissionResult = result\n"
        "                        ActivityCompat.requestPermissions(\n"
        "                            this@MainActivity,\n"
        "                            arrayOf(Manifest.permission.WRITE_EXTERNAL_STORAGE),\n"
        "                            1001,\n"
        "                        )\n"
        "                    }\n"
        "                }\n"
        "                else -> result.notImplemented()\n"
        "            }\n"
        "        }\n"
        "    }\n"
        "\n"
        "    override fun onRequestPermissionsResult(\n"
        "        requestCode: Int,\n"
        "        permissions: Array<out String>,\n"
        "        grantResults: IntArray,\n"
        "    ) {\n"
        "        super.onRequestPermissionsResult(requestCode, permissions, grantResults)\n"
        "        if (requestCode == 1001) {\n"
        "            val granted = grantResults.isNotEmpty() &&\n"
        "                grantResults[0] == PackageManager.PERMISSION_GRANTED\n"
        "            pendingPermissionResult?.success(granted)\n"
        "            pendingPermissionResult = null\n"
        "        }\n"
        "    }\n"
        "}\n"
    )
    MAIN_ACTIVITY.write_text(
        f"{package_line}\n\n"
        "import io.flutter.embedding.android.FlutterFragmentActivity\n"
        f"{imports}\n{body}",
        encoding="utf-8",
    )


def patch_manifest(project_id: str) -> None:
    """Прописывает Project ID RuStore в AndroidManifest."""
    if not MANIFEST.is_file():
        return
    text = MANIFEST.read_text(encoding="utf-8")
    text = re.sub(
        r'\s*<meta-data\s+android:name="'
        + re.escape(META_NAME)
        + r'"[^>]*/>',
        "",
        text,
    )
    meta = (
        f'\n        <meta-data android:name="{META_NAME}" '
        f'android:value="{project_id}" />'
    )
    text, count = re.subn(r"(<application\b[^>]*>)", r"\1" + meta, text, count=1)
    if count == 0:
        raise SystemExit("Не найден тег <application> в AndroidManifest.xml")
    MANIFEST.write_text(text, encoding="utf-8")


def patch_gradle() -> None:
    """Выравнивает Java/Kotlin JVM-таргеты для плагина RuStore."""
    gradle = FLUTTER / "android/build.gradle.kts"
    if not gradle.is_file():
        return
    text = gradle.read_text(encoding="utf-8")
    old_block = (
        "subprojects {\n"
        "    tasks.withType(org.gradle.api.tasks.compile.JavaCompile::class.java) {\n"
        '        sourceCompatibility = "17"\n'
        '        targetCompatibility = "17"\n'
        "    }\n"
        "}\n\n"
    )
    block = (
        "subprojects {\n"
        "    afterEvaluate {\n"
        "        tasks.withType(org.gradle.api.tasks.compile.JavaCompile::class.java) {\n"
        '            sourceCompatibility = "17"\n'
        '            targetCompatibility = "17"\n'
        "        }\n"
        "    }\n"
        "}\n\n"
    )
    if old_block in text:
        text = text.replace(old_block, block, 1)
    elif "afterEvaluate" not in text:
        text = text.replace("subprojects {", block + "subprojects {", 1)
    else:
        return
    gradle.write_text(text, encoding="utf-8")


def patch_gradle_properties() -> None:
    """Выравнивает Kotlin JVM target с Java target плагина RuStore."""
    path = FLUTTER / "android/gradle.properties"
    if not path.is_file():
        return
    text = path.read_text(encoding="utf-8")
    if "kotlin.jvmTarget" not in text:
        text = text.rstrip() + "\nkotlin.jvmTarget=1.8\n"
        path.write_text(text, encoding="utf-8")


def patch_plugin_gradle() -> None:
    """Выравнивает Java target в build.gradle плагина flutter_rustore_push."""
    config = FLUTTER / ".dart_tool/package_config.json"
    if not config.is_file():
        return
    packages = json.loads(config.read_text(encoding="utf-8")).get("packages", [])
    for package in packages:
        if package.get("name") != "flutter_rustore_push":
            continue
        root = Path(
            urllib.request.url2pathname(
                package["rootUri"].removeprefix("file:///")
            ).lstrip("/")
        )
        gradle = root / "android/build.gradle"
        if not gradle.is_file():
            return
        text = gradle.read_text(encoding="utf-8")
        if "JavaVersion.VERSION_17" not in text:
            text = text.replace("JavaVersion.VERSION_1_8", "JavaVersion.VERSION_17")
            gradle.write_text(text, encoding="utf-8")
        return


def main() -> None:
    """Выполняет подготовку после генерации шаблона Flet."""
    project_id = read_project_id()
    if not (FLUTTER / "lib/flet_generated.dart").is_file():
        raise SystemExit("Сначала выполните `flet build apk --arch arm64-v8a`")
    write_dart()
    register_extension()
    patch_main_activity()
    patch_manifest(project_id)
    patch_gradle()
    patch_gradle_properties()
    patch_plugin_gradle()
    print(
        f"RuStore Push, QR-сканер и настройки разрешений: сервисы, "
        f"расширения и project_id={project_id} подготовлены"
    )


if __name__ == "__main__":
    main()
