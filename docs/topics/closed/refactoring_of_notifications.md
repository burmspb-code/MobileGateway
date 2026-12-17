---
title: refactoring of notifications
status: closed
created: 2026-12-15
---

## Цель
Привести приём, обработку и отображение уведомлений в MobileGateway к единой архитектуре.

## Решено
- Конверт подключения — открытый подписанный тикет `v:4`: `provider`, `endpoint`, `request_id`, `expires_at` (TTL 170 сек), root-подписанный `cert` и `sig` провайдера. Проверка обеих подписей локальная, без identity-сервиса; новый провайдер не требует правки кода.
- Подтверждение идёт напрямую провайдеру: удостоверение устройства + proof ключом из Keystore; ответ подписан провайдером и несёт `push_topic`/`sender`. `sender` только для UI, фильтрация по `topic`/`providerId`.
- Провайдер берётся из конверта, а не из URL; deep-link имеет общий путь для всех источников.
- Сообщения получают `source` и `extra`; обработчики по `type` с generic fallback; `type` только отображает/сохраняет, не запускает действия.

## Сделано
- 2026-12-15 создана карточка темы в рамках `/o/start`.
- 2026-12-15 переписана спецификация конверта `docs/topics/rustore_push_qr_link.md` и согласована с ней сводка `docs/topics/rustore_push_contract.md`; решение зафиксировано в `docs/decisions.md`.
- 2026-12-15 код переведён на `v:4`: `push_channel.py` проверяет root-подписанный сертификат и подпись тикета; `identity.py` подтверждает канал proof устройства; `ChannelService` получает topic/sender из подписанного ответа; `sender` в `data` необязателен; `channel_disabled` сверяется по `topic`+`provider`. Сборка APK — только по команде пользователя.
- 2026-12-16 реализовано доверенное устройство: структурированные ошибки подтверждения (`IdentityRequestError` → `ChannelConfirmError` → UI) и ранняя сверка `identity.device_id`.
- 2026-12-17 регистрация стала фоновой: `enroll_by_build_key()` при первом запуске, удалены ручной код и карточка «Устройство и связывание»; ID устройства и кнопка копирования перенесены в «Служебные действия», добавлен нативный Clipboard-сервис.
- 2026-12-17 подтверждена ошибка Android 9 (`no such algorithm: Ed25519 for provider AndroidKeyStore`); добавлен запасной путь `DeviceKeys` через приватный `device_key_fallback.json`. `ruff check .` чисто, 209 тестов. Сборка APK — только по команде пользователя.

## Блокировка
Нет.

## Следующий шаг
Нет — тема закрыта.

## Итог
Подписка на уведомления переведена на конверт v4 с root-подписанным сертификатом провайдера. Устройство регистрируется автоматически по ключу сборки; на Android 9 работает запасной путь для ключа. Daily Journal принимает proof с `request_id` в подписи. Подключение проверено на телефоне: канал подключён, push пришёл. `ruff check .` чисто, `pytest` — 209 тестов.

## Файлы
- `main.py`
- `src/core/push.py`
- `src/core/push_channel.py`
- `src/core/push_channels.py`
- `src/core/identity.py`
- `src/core/device_keys.py`
- `src/core/clipboard.py`
- `src/core/channel_store.py`
- `src/ui/views/notifications_view.py`
- `src/ui/app_shell.py`
- `scripts/push_ui_demo.py`
- `scripts/prepare_push.py`
- `scripts/build_apk.py`
- `scripts/clipboard_service.dart.tpl`
- `scripts/device_keys_service.dart.tpl`
- `scripts/generate_build_key.py`
- `scripts/prepare_build_key.py`
- `scripts/check_push_build.py`
- `build_key.json.example`
- `tests/push_data.py`
- `tests/test_identity.py`
- `tests/test_device_keys.py`
- `docs/identity-service-instruction.md`
- `docs/trusted-device-instruction.md`
- `docs/topics/rustore_push_qr_link.md`
- `docs/topics/rustore_push_contract.md`
- `docs/topics/refactoring_of_notifications.md`
- `docs/topics/INDEX.md`
- `docs/handoff.md`

## Затронутые темы
- [RuStore Push](./closed/rustore_push.md) — 2026-12-15 изменены `docs/topics/rustore_push_qr_link.md`, `docs/topics/rustore_push_contract.md` и код push-подсистемы: подписанный тикет v:4 с root-сертификатом провайдера вместо v:1–v:3; проверить при возобновлении.
- [Рефакторинг по архитектуре сервера](./closed/server_architecture_refactoring.md), [Старт](./closed/start.md) — 2026-12-15 затронут общий `pyproject.toml`: intent-filter переведён на `/app/push/link/`; проверить при возобновлении.
- [Камера](./camera.md), [Подключение к mib_server](./mib_server.md), [Синхронизация с контрактом API-server](./closed/api_contract_sync.md), [Рабочие окна модулей](./closed/camera_workspace.md), [Сохранение видео камеры](./closed/save_camera_video.md), [Рефакторинг по архитектуре сервера](./closed/server_architecture_refactoring.md), [Старт](./closed/start.md) — 2026-12-15 затронут общий `docs/decisions.md`: решение о конверте v:4; проверить при возобновлении.
- [Камера](./camera.md), [Модуль Camera](./camera_module.md), [Модуль Health](./health_module.md), [Подключение к mib_server](./mib_server.md), [Синхронизация с контрактом API-server](./closed/api_contract_sync.md), [Рабочие окна модулей](./closed/camera_workspace.md), [GUI](./closed/gui.md), [Фиксы подключения модулей](./closed/module_connection_fixes.md), [Сохранение видео камеры](./closed/save_camera_video.md), [Рефакторинг по архитектуре сервера](./closed/server_architecture_refactoring.md), [Старт](./closed/start.md), [Шаг 2](./closed/step_2.md) — 2026-12-17 затронуты общие `main.py`, `src/ui/app_shell.py`, `src/ui/views/settings_view.py`, скрипты сборки, `docs/decisions.md`, `docs/handoff.md`; проверить при возобновлении.
- _заполняется при пересечении файлов с другими темами_

## Связи
- _заполняется, когда другая тема затронула файлы этой темы_
