---
title: refactoring of notifications
status: active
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
- 2026-12-18 по `/o/start` синхронизированы универсальные файлы из `_agent-kit`; локальный выбор моделей сохранён (режим одной модели, `opencode/hy4-flash-free`), `ruff check .` чисто.
- 2026-12-18 выполнена быстрая команда one-model: возвращена слабая модель `tokenharbor/deepseek-v4.1-flash:free` в `opencode.json`, командах `/o/*` и `docs/agent-settings.md`.

## Блокировка
Нет.

## Следующий шаг
Уточнить границы рефакторинга: какие уведомления (push, ошибки, статус каналов) и какие файлы входят в тему.

## Файлы
- `main.py`
- `src/core/push.py`
- `src/core/push_channel.py`
- `src/core/push_channels.py`
- `src/core/identity.py`
- `src/core/device_keys.py`
- `src/core/channel_store.py`
- `src/ui/views/notifications_view.py`
- `src/ui/app_shell.py`
- `scripts/push_ui_demo.py`
- `scripts/prepare_push.py`
- `scripts/check_push_build.py`
- `tests/push_data.py`
- `tests/test_identity.py`
- `docs/identity-service-instruction.md`
- `docs/topics/refactoring_of_notifications.md`
- `docs/topics/INDEX.md`
- `docs/handoff.md`

## Затронутые темы
- [RuStore Push](./closed/rustore_push.md) — 2026-12-15 изменены `docs/topics/rustore_push_qr_link.md`, `docs/topics/rustore_push_contract.md` и код push-подсистемы: подписанный тикет v:4 с root-сертификатом провайдера вместо v:1–v:3; проверить при возобновлении.
- [Рефакторинг по архитектуре сервера](./closed/server_architecture_refactoring.md), [Старт](./closed/start.md) — 2026-12-15 затронут общий `pyproject.toml`: intent-filter переведён на `/app/push/link/`; проверить при возобновлении.
- [Камера](./camera.md), [Подключение к mib_server](./mib_server.md), [Синхронизация с контрактом API-server](./closed/api_contract_sync.md), [Рабочие окна модулей](./closed/camera_workspace.md), [Сохранение видео камеры](./closed/save_camera_video.md), [Рефакторинг по архитектуре сервера](./closed/server_architecture_refactoring.md), [Старт](./closed/start.md) — 2026-12-15 затронут общий `docs/decisions.md`: решение о самодостаточном конверте v:3; проверить при возобновлении.
- [Камера](./camera.md), [Подключение к mib_server](./mib_server.md) — 2026-12-18 затронут общий `docs/handoff.md` при синхронизации агентских файлов; проверить при возобновлении.
- [Рефакторинг по архитектуре сервера](./closed/server_architecture_refactoring.md), [Старт](./closed/start.md) — 2026-12-18 затронуты общие `AGENTS.md`, `docs/workflow.md`, `КОМАНДЫ.md`, `ИНСТРУКЦИЯ.md` и `.opencode/commands/o/*.md`; проверить при возобновлении.
- _заполняется при пересечении файлов с другими темами_

## Связи
- [Старт](./closed/start.md), [Рефакторинг по архитектуре сервера](./closed/server_architecture_refactoring.md) — 2026-12-18 синхронизация универсальных файлов из `_agent-kit`, локальный выбор моделей сохранён; проверить при возобновлении.
