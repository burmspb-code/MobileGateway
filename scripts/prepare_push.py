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
DEVICE_KEYS_TEMPLATE = ROOT / "scripts/device_keys_service.dart.tpl"
CLIPBOARD_TEMPLATE = ROOT / "scripts/clipboard_service.dart.tpl"
CODEC_PROBE_TEMPLATE = ROOT / "scripts/codec_probe_service.dart.tpl"
FLUTTER = ROOT / "build/flutter"
FLET_VIDEO_DART = ROOT / "build/flutter-packages/flet_video/lib/src/video.dart"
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
    (FLUTTER / "lib/device_keys_service.dart").write_text(
        DEVICE_KEYS_TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8"
    )
    (FLUTTER / "lib/clipboard_service.dart").write_text(
        CLIPBOARD_TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8"
    )
    (FLUTTER / "lib/codec_probe_service.dart").write_text(
        CODEC_PROBE_TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8"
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
        "import 'device_keys_service.dart' as device_keys;": (
            "  device_keys.Extension(),"
        ),
        "import 'clipboard_service.dart' as clipboard;": (
            "  clipboard.Extension(),"
        ),
        "import 'codec_probe_service.dart' as codec_probe;": (
            "  codec_probe.Extension(),"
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
    imports = (
        "import android.Manifest\n"
        "import android.app.Notification\n"
        "import android.app.NotificationChannel\n"
        "import android.app.NotificationManager\n"
        "import android.app.PendingIntent\n"
        "import android.app.Service\n"
        "import android.content.Context\n"
        "import android.content.Intent\n"
        "import android.content.pm.PackageManager\n"
        "import android.media.MediaCodecList\n"
        "import android.net.Uri\n"
        "import android.os.Build\n"
        "import android.os.IBinder\n"
        "import android.provider.Settings\n"
        "import androidx.core.app.ActivityCompat\n"
        "import androidx.core.app.NotificationCompat\n"
        "import androidx.core.app.NotificationManagerCompat\n"
        "import androidx.core.content.ContextCompat\n"
        "import io.flutter.embedding.engine.FlutterEngine\n"
        "import io.flutter.plugin.common.MethodChannel\n"
        "import android.security.keystore.KeyGenParameterSpec\n"
        "import android.security.keystore.KeyProperties\n"
        "import java.security.KeyPairGenerator\n"
        "import java.security.KeyStore\n"
        "import java.security.PrivateKey\n"
        "import java.security.Signature\n"
        "import java.util.Base64\n"
    )
    package_line = next(
        (line for line in text.splitlines() if line.startswith("package ")),
        "package ru.mib.mobilegateway",
    )
    body = (
        "class MainActivity : FlutterFragmentActivity() {\n"
        "    private var pendingPermissionResult: MethodChannel.Result? = null\n"
        "    private var pendingNotificationResult: MethodChannel.Result? = null\n"
        "\n"
        "    override fun onCreate(savedInstanceState: android.os.Bundle?) {\n"
        "        super.onCreate(savedInstanceState)\n"
        "        ensureHighImportanceChannels()\n"
        "    }\n"
        "\n"
        "    private fun notificationPrefs(): android.content.SharedPreferences =\n"
        '        getSharedPreferences("mg_notification_options", Context.MODE_PRIVATE)\n'
        "\n"
        "    private fun createNotificationChannel(manager: NotificationManager, channelId: String) {\n"
        "        val channel = NotificationChannel(\n"
        '            channelId, "Уведомления", NotificationManager.IMPORTANCE_HIGH\n'
        "        ).apply {\n"
        '            description = "Оповещения приложения"\n'
        "            setShowBadge(true)\n"
        "            lockscreenVisibility = Notification.VISIBILITY_PUBLIC\n"
        "            enableVibration(true)\n"
        "            setVibrationPattern(longArrayOf(0, 250, 150, 250))\n"
        "            enableLights(true)\n"
        "            setLightColor(android.graphics.Color.WHITE)\n"
        "            setSound(\n"
        "                Settings.System.DEFAULT_NOTIFICATION_URI,\n"
        "                Notification.AUDIO_ATTRIBUTES_DEFAULT,\n"
        "            )\n"
        "        }\n"
        "        manager.createNotificationChannel(channel)\n"
        "    }\n"
        "\n"
        "    private fun ensureHighImportanceChannels(forceReset: Boolean = false) {\n"
        "        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return\n"
        "        val manager = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager\n"
        '        for (id in listOf("mg_notifications", "ru.mail.vkpns.default_notification_channel")) {\n'
        "            val existing = manager.getNotificationChannel(id)\n"
        "            if (existing == null || forceReset ||\n"
        "                existing.importance != NotificationManager.IMPORTANCE_HIGH\n"
        "            ) {\n"
        "                if (existing != null) manager.deleteNotificationChannel(id)\n"
        "                createNotificationChannel(manager, id)\n"
        "            }\n"
        "        }\n"
        "    }\n"
        "\n"
        "    private fun setNotificationOptions(sound: Boolean, vibration: Boolean) {\n"
        "        ensureHighImportanceChannels(true)\n"
        "    }\n"
        "\n"
        "    private fun notificationDiagnostics(): Map<String, Any?> {\n"        "        val manager = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager\n"        "        val prefs = notificationPrefs()\n"        "        val api = Build.VERSION.SDK_INT\n"        '        val sdkChannel = if (api >= Build.VERSION_CODES.O) {\n'        '            manager.getNotificationChannel("ru.mail.vkpns.default_notification_channel")\n'        "        } else null\n"        '        val mgChannel = if (api >= Build.VERSION_CODES.O) {\n'        '            manager.getNotificationChannel("mg_notifications")\n'        "        } else null\n"        "        val meta = try {\n"        "            packageManager.getApplicationInfo(packageName, PackageManager.GET_META_DATA).metaData\n"        "        } catch (e: Exception) { null }\n"        "        return mapOf(\n"        '            "sdk" to (sdkChannel?.importance ?: -1),\n'        '            "mg" to (mgChannel?.importance ?: -1),\n'        '            "dnd" to (if (api >= Build.VERSION_CODES.N) manager.currentInterruptionFilter else -1),\n'        '            "enabled" to NotificationManagerCompat.from(this).areNotificationsEnabled(),\n'        '            "asked" to prefs.getBoolean("permissionAsked", false),\n'        '            "mg_badge" to mgChannel?.canShowBadge(),\n'        '            "mg_lights" to mgChannel?.shouldShowLights(),\n'        '            "mg_vibration" to mgChannel?.shouldVibrate(),\n'        '            "mg_sound" to mgChannel?.sound?.toString(),\n'        '            "mg_lockscreen" to mgChannel?.lockscreenVisibility,\n'        '            "metaChannel" to meta?.getString("ru.rustore.sdk.pushclient.default_notification_channel_id"),\n'        "        )\n"        "    }\n"        "\n"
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
        '                "background" -> {\n'
        "                    moveTaskToBack(true)\n"
        "                    result.success(null)\n"
        "                }\n"
        '                "startForeground" -> {\n'
        "                    ContextCompat.startForegroundService(\n"
        "                        this@MainActivity,\n"
        "                        Intent(this@MainActivity, MgForegroundService::class.java),\n"
        "                    )\n"
        "                    result.success(null)\n"
        "                }\n"
        '                "stopForeground" -> {\n'
        "                    stopService(Intent(this@MainActivity, MgForegroundService::class.java))\n"
        "                    result.success(null)\n"
        "                }\n"
        '                "hasNotificationPermission" -> {\n'
        "                    val granted = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {\n"
        "                        ContextCompat.checkSelfPermission(\n"
        "                            this@MainActivity,\n"
        "                            Manifest.permission.POST_NOTIFICATIONS,\n"
        "                        ) == PackageManager.PERMISSION_GRANTED\n"
        "                    } else {\n"
        "                        true\n"
        "                    }\n"
        "                    result.success(granted)\n"
        "                }\n"
        '                "requestNotificationPermission" -> {\n'
        "                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&\n"
        "                        ContextCompat.checkSelfPermission(\n"
        "                            this@MainActivity,\n"
        "                            Manifest.permission.POST_NOTIFICATIONS,\n"
        "                        ) != PackageManager.PERMISSION_GRANTED\n"
        "                    ) {\n"
        "                        pendingNotificationResult = result\n"
        "                        ActivityCompat.requestPermissions(\n"
        "                            this@MainActivity,\n"
        "                            arrayOf(Manifest.permission.POST_NOTIFICATIONS),\n"
        "                            1002,\n"
        "                        )\n"
        "                    } else {\n"
        "                        result.success(true)\n"
        "                    }\n"
        "                }\n"
        '                "requestNotificationPermissionOnce" -> {\n'
        "                    val prefs = notificationPrefs()\n"
        "                    if (ContextCompat.checkSelfPermission(\n"
        "                            this@MainActivity,\n"
        "                            Manifest.permission.POST_NOTIFICATIONS,\n"
        "                        ) == PackageManager.PERMISSION_GRANTED\n"
        "                    ) {\n"
        "                        ensureHighImportanceChannels()\n"
        "                        result.success(true)\n"
        "                    } else if (prefs.getBoolean(\"permissionAsked\", false)) {\n"
        "                        result.success(false)\n"
        "                    } else {\n"
        '                        prefs.edit().putBoolean("permissionAsked", true).apply()\n'
        "                        pendingNotificationResult = result\n"
        "                        ActivityCompat.requestPermissions(\n"
        "                            this@MainActivity,\n"
        "                            arrayOf(Manifest.permission.POST_NOTIFICATIONS),\n"
        "                            1002,\n"
        "                        )\n"
        "                    }\n"
        "                }\n"
        '                "openNotificationSettings" -> {\n'
        '                    val intent = Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)\n'
        '                        .putExtra(Settings.EXTRA_APP_PACKAGE, packageName)\n'
        "                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)\n"
        "                    try {\n"
        "                        startActivity(intent)\n"
        "                    } catch (e: Exception) {\n"
        '                        val details = Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS)\n'
        '                            .setData(Uri.parse("package:$packageName"))\n'
        "                            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)\n"
        "                        startActivity(details)\n"
        "                    }\n"
        "                    result.success(null)\n"
        "                }\n"
        '                "setNotificationOptions" -> {\n'
        "                    val sound = call.argument<Boolean>(\"sound\") ?: true\n"
        "                    val vibration = call.argument<Boolean>(\"vibration\") ?: true\n"
        "                    setNotificationOptions(sound, vibration)\n"
        "                    result.success(null)\n"
        "                }\n"
        '                "getNotificationDiagnostics" -> {\n'
        "                    result.success(notificationDiagnostics())\n"
        "                }\n"
        "                else -> result.notImplemented()\n"
        "            }\n"
        "        }\n"
        "\n"
        "        MethodChannel(\n"
        "            flutterEngine.dartExecutor.binaryMessenger,\n"
        '            "ru.mib.mobilegateway/devicekeys",\n'
        "        ).setMethodCallHandler { call, result ->\n"
        '            val alias = "mg_device_key"\n'
        '            when (call.method) {\n'
        '                "generate" -> {\n'
        "                    try {\n"
        '                        val generator = KeyPairGenerator.getInstance("Ed25519", "AndroidKeyStore")\n'
        "                        generator.initialize(\n"
        "                            KeyGenParameterSpec.Builder(alias, KeyProperties.PURPOSE_SIGN).build()\n"
        "                        )\n"
        "                        generator.generateKeyPair()\n"
        '                        val store = KeyStore.getInstance("AndroidKeyStore")\n'
        "                        store.load(null)\n"
        "                        val raw = store.getCertificate(alias).publicKey.encoded.takeLast(32).toByteArray()\n"
        "                        result.success(Base64.getUrlEncoder().withoutPadding().encodeToString(raw))\n"
        "                    } catch (error: Exception) {\n"
        '                        result.error("KEY_ERROR", error.message, null)\n'
        "                    }\n"
        "                }\n"
        '                "publicKey" -> {\n'
        "                    try {\n"
        '                        val store = KeyStore.getInstance("AndroidKeyStore")\n'
        "                        store.load(null)\n"
        "                        val cert = store.getCertificate(alias)\n"
        "                        if (cert == null) {\n"
        "                            result.success(null)\n"
        "                        } else {\n"
        "                            val raw = cert.publicKey.encoded.takeLast(32).toByteArray()\n"
        "                            result.success(Base64.getUrlEncoder().withoutPadding().encodeToString(raw))\n"
        "                        }\n"
        "                    } catch (error: Exception) {\n"
        '                        result.error("KEY_ERROR", error.message, null)\n'
        "                    }\n"
        "                }\n"
        '                "sign" -> {\n'
        "                    try {\n"
        '                        val data = Base64.getUrlDecoder().decode(call.argument<String>("data"))\n'
        '                        val store = KeyStore.getInstance("AndroidKeyStore")\n'
        "                        store.load(null)\n"
        '                        val key = store.getKey(alias, null) as PrivateKey\n'
        '                        val signer = Signature.getInstance("Ed25519")\n'
        "                        signer.initSign(key)\n"
        "                        signer.update(data)\n"
        "                        val out = signer.sign()\n"
        "                        result.success(Base64.getUrlEncoder().withoutPadding().encodeToString(out))\n"
        "                    } catch (error: Exception) {\n"
        '                        result.error("KEY_ERROR", error.message, null)\n'
        "                    }\n"
        "                }\n"
        "                else -> result.notImplemented()\n"
        "            }\n"
        "        }\n"
        "\n"
        "        MethodChannel(\n"
        "            flutterEngine.dartExecutor.binaryMessenger,\n"
        '            "ru.mib.mobilegateway/clipboard",\n'
        "        ).setMethodCallHandler { call, result ->\n"
        '            when (call.method) {\n'
        '                "copy" -> {\n'
        '                    val text = call.argument<String>("text") ?: ""\n'
        "                    val clipboard = getSystemService(\n"
        "                        android.content.Context.CLIPBOARD_SERVICE\n"
        "                    ) as android.content.ClipboardManager\n"
        '                    clipboard.setPrimaryClip(\n'
        '                        android.content.ClipData.newPlainText("device_id", text)\n'
        "                    )\n"
        "                    result.success(null)\n"
        "                }\n"
        "                else -> result.notImplemented()\n"
        "            }\n"
        "        }\n"
        "\n"
        "        MethodChannel(\n"
        "            flutterEngine.dartExecutor.binaryMessenger,\n"
        '            "ru.mib.mobilegateway/codecs",\n'
        "        ).setMethodCallHandler { call, result ->\n"
        '            when (call.method) {\n'
        '                "supported" -> {\n'
        "                    try {\n"
        "                        val types = MediaCodecList(MediaCodecList.REGULAR_CODECS)\n"
        "                            .codecInfos\n"
        "                            .filter { !it.isEncoder }\n"
        "                            .flatMap { it.supportedTypes.asList() }\n"
        "                        result.success(\n"
        "                            mapOf(\n"
        '                                "avc" to types.contains("video/avc"),\n'
        '                                "hevc" to types.contains("video/hevc"),\n'
        "                            )\n"
        "                        )\n"
        "                    } catch (error: Exception) {\n"
        '                        result.error("CODEC_ERROR", error.message, null)\n'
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
        "        } else if (requestCode == 1002) {\n"
        "            val granted = grantResults.isNotEmpty() &&\n"
        "                grantResults[0] == PackageManager.PERMISSION_GRANTED\n"
        "            if (granted) ensureHighImportanceChannels(true)\n"
        "            pendingNotificationResult?.success(granted)\n"
        "            pendingNotificationResult = null\n"
        "        }\n"
        "    }\n"
        "}\n"
        "\n"
        "class MgForegroundService : Service() {\n"
        "    companion object {\n"
        '        private const val CHANNEL_ID = "mg_background"\n'
        "        private const val NOTIFICATION_ID = 1\n"
        "    }\n"
        "\n"
        "    override fun onBind(intent: Intent?): IBinder? = null\n"
        "\n"
        "    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {\n"
        "        startForeground(NOTIFICATION_ID, buildNotification())\n"
        "        return START_STICKY\n"
        "    }\n"
        "\n"
        "    private fun buildNotification(): Notification {\n"
        "        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {\n"
        "            val manager = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager\n"
        "            val existing = manager.getNotificationChannel(CHANNEL_ID)\n"
        "            if (existing == null ||\n"
        "                existing.importance != NotificationManager.IMPORTANCE_NONE\n"
        "            ) {\n"
        "                if (existing != null) manager.deleteNotificationChannel(CHANNEL_ID)\n"
        "                val channel = NotificationChannel(\n"
        '                    CHANNEL_ID, "Работа в фоне", NotificationManager.IMPORTANCE_NONE\n'
        "                ).apply {\n"
        '                    description = "Служебный канал фоновой работы, скрыт из шторки"\n'
        "                    setShowBadge(false)\n"
        "                    setSound(null, null)\n"
        "                    enableVibration(false)\n"
        "                    lockscreenVisibility = Notification.VISIBILITY_SECRET\n"
        "                }\n"
        "                manager.createNotificationChannel(channel)\n"
        "            }\n"
        "        }\n"
        "        val intent = Intent(this, MainActivity::class.java).apply {\n"
        "            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP\n"
        "        }\n"
        "        val immutable = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {\n"
        "            PendingIntent.FLAG_IMMUTABLE\n"
        "        } else {\n"
        "            0\n"
        "        }\n"
        "        val pendingIntent = PendingIntent.getActivity(\n"
        "            this, 0, intent, PendingIntent.FLAG_UPDATE_CURRENT or immutable,\n"
        "        )\n"
        "        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {\n"
        "            Notification.Builder(this, CHANNEL_ID)\n"
        "                .setSmallIcon(android.R.drawable.ic_dialog_info)\n"
        '                .setContentTitle("Mobile Gateway")\n'
        '                .setContentText("Приложение работает в фоне для уведомлений")\n'
        "                .setContentIntent(pendingIntent)\n"
        "                .setOngoing(true)\n"
        "                .setPriority(Notification.PRIORITY_MIN)\n"
        "                .setCategory(Notification.CATEGORY_SERVICE)\n"
        "                .setVisibility(Notification.VISIBILITY_SECRET)\n"
        "                .setVibrate(null)\n"
        "                .setSound(null, null)\n"
        "                .build()\n"
        "        } else {\n"
        "            NotificationCompat.Builder(this, CHANNEL_ID)\n"
        "                .setSmallIcon(android.R.drawable.ic_dialog_info)\n"
        '                .setContentTitle("Mobile Gateway")\n'
        '                .setContentText("Приложение работает в фоне для уведомлений")\n'
        "                .setContentIntent(pendingIntent)\n"
        "                .setOngoing(true)\n"
        "                .setPriority(NotificationCompat.PRIORITY_MIN)\n"
        "                .setVisibility(Notification.VISIBILITY_SECRET)\n"
        "                .setSound(null)\n"
        "                .setVibrate(null)\n"
        "                .build()\n"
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
    pattern = (
        r'(<meta-data\s+android:name="'
        + re.escape(META_NAME)
        + r'"\s+android:value=")[^"]*("[^\n]*?/>)'
    )
    text, count = re.subn(pattern, lambda m: m.group(1) + project_id + m.group(2), text, count=1)
    if count == 0:
        meta = (
            f'\n        <meta-data android:name="{META_NAME}" '
            f'android:value="{project_id}" />'
        )
        text, count = re.subn(r"(<application\b[^>]*>)", r"\1" + meta, text, count=1)
        if count == 0:
            raise SystemExit("Не найден тег <application> в AndroidManifest.xml")
    sdk_channel_meta_name = "ru.rustore.sdk.pushclient.default_notification_channel_id"
    if sdk_channel_meta_name not in text:
        meta = (
            f'\n        <meta-data android:name="{sdk_channel_meta_name}"'
            ' android:value="mg_notifications" />'
        )
        text, count = re.subn(r"(<application\b[^>]*>)", r"\1" + meta, text, count=1)
        if count == 0:
            raise SystemExit("Не найден тег <application> в AndroidManifest.xml")
    for permission in (
        "android.permission.FOREGROUND_SERVICE",
        "android.permission.FOREGROUND_SERVICE_DATA_SYNC",
    ):
        if f'android:name="{permission}"' not in text:
            text, count = re.subn(
                r"(<manifest\b[^>]*>)",
                r'\1\n    <uses-permission android:name="' + permission + '" />',
                text,
                count=1,
            )
            if count == 0:
                raise SystemExit("Не найден тег <manifest> в AndroidManifest.xml")
    service = (
        '\n        <service android:name=".MgForegroundService"'
        ' android:foregroundServiceType="dataSync" android:exported="false" />'
    )
    if 'android:name=".MgForegroundService"' not in text:
        text, count = re.subn(r"(<application\b[^>]*>)", r"\1" + service, text, count=1)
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


def patch_flet_video_orientation() -> None:
    """Оставляет полноэкранный режим плеера в вертикальной ориентации."""
    if not FLET_VIDEO_DART.is_file():
        return
    text = FLET_VIDEO_DART.read_text(encoding="utf-8")
    old = (
        "    widget.control.triggerEvent(\"enter_fullscreen\");\n"
        "    await defaultEnterNativeFullscreen();"
    )
    new = (
        "    widget.control.triggerEvent(\"enter_fullscreen\");\n"
        "    await SystemChrome.setEnabledSystemUIMode(\n"
        "      SystemUiMode.immersiveSticky,\n"
        "      overlays: [],\n"
        "    );\n"
        "    await SystemChrome.setPreferredOrientations(\n"
        "      [DeviceOrientation.portraitUp],\n"
        "    );"
    )
    if "DeviceOrientation.portraitUp" in text:
        return
    if old not in text:
        raise SystemExit(
            "Не найден вызов defaultEnterNativeFullscreen() в flet_video — "
            "проверьте версию пакета перед сборкой APK"
        )
    if "import 'package:flutter/services.dart';" not in text:
        text = text.replace(
            "import 'package:flet/flet.dart';",
            "import 'package:flet/flet.dart';\nimport 'package:flutter/services.dart';",
            1,
        )
    text = text.replace(old, new, 1)
    FLET_VIDEO_DART.write_text(text, encoding="utf-8")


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
    patch_flet_video_orientation()
    print(
        f"RuStore Push, QR-сканер, настройки разрешений, foreground-сервис уведомлений, "
        f"ключи устройства и портретный fullscreen плеера: сервисы, расширения и "
        f"project_id={project_id} подготовлены"
    )


if __name__ == "__main__":
    main()
