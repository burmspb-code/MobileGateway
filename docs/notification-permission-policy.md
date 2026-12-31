# Политика уведомлений MobileGateway (с 31.12.2026)

Документ фиксирует итоговую схему разрешений и канала уведомлений после device-теста 31.12.2026. Предыдущие решения с карточкой «Уведомления в фоне» и встроенным окном «Понятно» отменены; их хронология остаётся в `docs/decisions.md`.

## Принятая схема

1. **При первичной настройке приложения** (сразу после `_prepare_storage`, поясняющий `AlertDialog` «Уведомления») вызывается `AppSettings.request_notification_permission_once()` → `POST_NOTIFICATIONS`, так же как запрашивается доступ к файлам. Флаг `permissionAsked` в `SharedPreferences` (`mg_notification_options`) гарантирует один системный диалог на установку.
2. **При согласии пользователя** нативные каналы `mg_notifications` и `ru.mail.vkpns.default_notification_channel` пересоздаются со всеми включёнными параметрами (таблица ниже), запускается `MgForegroundService` (`START_STICKY`, тихий канал `mg_background`).
3. **После этого уведомления можно отключить только в системных Настройках Android** (разрешение приложения или параметры канала). Внутренняя карточка «Уведомления в фоне», чекбоксы «Всплывающее окно», «Звуковой сигнал», «Вибрация» и встроенное окно уведомлений удалены.
4. **При отказе** приложение работает без блокировки; `AppShell` показывает плашку «Уведомления отключены в настройках Android…» с кнопкой «Включить» → `Settings.ACTION_APP_NOTIFICATION_SETTINGS`. Повторного системного диалога нет. FGS не запускается. `POST_NOTIFICATIONS` на Android 13+ отключает **все** уведомления, включая шторку; состояние «только в шторке» возникает, когда разрешение дано, но важность канала понижена в системных настройках.
5. При последующих запусках `ensureHighImportanceChannels()` пересоздаёт канал только если его нет или важность ниже `IMPORTANCE_HIGH`, чтобы не перезаписывать выбор пользователя.

## Соответствие семи системных переключателей API Android

| Переключатель в Настройках Android | Как включается приложением | Источник |
|---|---|---|
| Показывать уведомления | `POST_NOTIFICATIONS` (runtime-разрешение, диалог при первом запуске) | [Notifications runtime permission](https://developer.android.com/develop/ui/views/notifications/notification-permission) |
| Метка на значке приложения | `NotificationChannel.setShowBadge(true)` | [NotificationChannel](https://developer.android.com/reference/android/app/NotificationChannel#setShowBadge(boolean)), [Badges](https://developer.android.com/develop/ui/views/notifications/badges) |
| Всплывающие уведомления | `NotificationChannel(..., IMPORTANCE_HIGH)` (Urgent) | [Notification channels](https://developer.android.com/develop/ui/views/notifications/channels#importance) |
| Экран блокировки | `setLockscreenVisibility(VISIBILITY_PUBLIC)` | [NotificationChannel](https://developer.android.com/reference/android/app/NotificationChannel#setLockscreenVisibility(int)) |
| Разрешить звуки | `setSound(Settings.System.DEFAULT_NOTIFICATION_URI, Notification.AUDIO_ATTRIBUTES_DEFAULT)` | [NotificationChannel](https://developer.android.com/reference/android/app/NotificationChannel#setSound(android.net.Uri,android.media.AudioAttributes)) |
| Разрешить вибрацию | `enableVibration(true)` + `setVibrationPattern(longArrayOf(0, 250, 150, 250))` | [NotificationChannel](https://developer.android.com/reference/android/app/NotificationChannel#enableVibration(boolean)) |
| Разрешить световую индикацию | `enableLights(true)` + `setLightColor(android.graphics.Color.WHITE)` (на устройствах с LED) | [NotificationChannel](https://developer.android.com/reference/android/app/NotificationChannel#enableLights(boolean)) |

`NotificationChannel` создаётся **до** передачи в `NotificationManager.createNotificationChannel()`: официальная документация прямо запрещает изменять поведение уже созданного канала программно — после создания полный контроль у пользователя. RuStore Topics API не имеет полей для badge/света/вибрации, они задаются только каналом на устройстве (см. `docs/rustore-notification-channel-requirements.md`).

## Затронутые файлы

- `main.py` — `_prepare_notifications()` (однократный запрос после `_prepare_storage`).
- `src/core/app_settings.py` — `request_notification_permission_once()`, `open_notification_settings()`, `has_notification_permission()`.
- `scripts/app_settings_service.dart.tpl` — проброс новых методов через `MethodChannel`.
- `scripts/prepare_push.py` — Kotlin `MainActivity`: `requestNotificationPermissionOnce`, `openNotificationSettings`, `permissionAsked`, `createNotificationChannel`/`ensureHighImportanceChannels`, расширенная `notificationDiagnostics()`.
- `src/ui/app_shell.py` — плашка при отказе, `_sync_foreground_service()`, `_open_notification_settings()`, удаление оверлея; `src/ui/views/settings_view.py` — удалена карточка «Уведомления в фоне».
- `scripts/check_push_build.py`, `tests/test_app_settings.py`, `tests/test_app_shell.py`, `tests/test_build_apk.py` — проверки новых методов, флагов канала и отказа.

## Диагностика и проверка

В `MobileGateway/.logs/app.jsonl` пишутся `notification_permission_requested`, `notification_permission_state`, `notification_channel_diagnostics`. Ожидаемые значения после согласия: `enabled=True`, `asked=True`, `mg=4`, `sdk=4`, `mg_badge=True`, `mg_lights=True`, `mg_vibration=True`, `mg_sound=content://settings/system/notification_sound`, `dnd=1`, `metaChannel=mg_notifications`. Приложение задаёт `lockscreenVisibility = VISIBILITY_PUBLIC (1)`, но на тестовом устройстве система принудительно возвращает `mg_lockscreen=-1000` (`VISIBILITY_SECRET`) для обоих каналов — это системное ограничение показа на экране блокировки, а не `VISIBILITY_PUBLIC`.

Чтобы проверить сценарий первого запуска на уже используемом устройстве, установите APK с очисткой данных приложения (или сбросьте уведомления в системных настройках и очистите данные). Ограничения, не решаемые кодом: системный «Не беспокоить», принудительное скрытие уведомлений на экране блокировки прошивкой и OEM-переключатели heads-up.
