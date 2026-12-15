---
title: refactoring of notifications
status: active
created: 2026-12-15
---

## Цель
Привести приём, обработку и отображение уведомлений в MobileGateway к единой архитектуре.

## Решено
- Конверт подключения переделывается под универсальный сервис без обратной совместимости: `v:2`, обязательный `provider`, реестр провайдеров, подпись root-ключом реестра и провайдерным ключом конверта, проверка домена по `allowed_endpoints`.
- Провайдер берётся из конверта, а не из URL; deep-link имеет общий путь для всех источников.
- Сообщения получают `source` и `extra`; обработчики по `type` с generic fallback; `type` только отображает/сохраняет, не запускает действия.

## Сделано
- 2026-12-15 создана карточка темы в рамках `/o/start`.
- 2026-12-15 переписана спецификация конверта `docs/topics/rustore_push_qr_link.md` и согласована с ней сводка `docs/topics/rustore_push_contract.md`; решение зафиксировано в `docs/decisions.md`.
- 2026-12-15 код переведён на v:2: добавлены `push_channel_keys.py` (реестр и root-ключ) и `push_providers.py`, обновлены `push_channel.py`, `push_channels.py`, `channel_store.py`, `notifications_view.py`, `pyproject.toml`, генератор ключей и тесты; `ruff check .` чисто, 201 тест.

## Блокировка
Нет.

## Следующий шаг
Уточнить границы рефакторинга: какие уведомления (push, ошибки, статус каналов) и какие файлы входят в тему.

## Файлы
- `main.py`
- `src/core/push.py`
- `src/core/push_channel.py`
- `src/core/push_channels.py`
- `src/core/push_channel_keys.py`
- `src/ui/app_shell.py`
- `scripts/push_ui_demo.py`
- `scripts/prepare_push.py`
- `scripts/generate_push_channel_keys.py`
- `scripts/check_push_build.py`
- `tests/signing.py`
- `docs/topics/refactoring_of_notifications.md`
- `docs/topics/INDEX.md`
- `docs/handoff.md`

## Затронутые темы
- [RuStore Push](./closed/rustore_push.md) — 2026-12-15 изменены `docs/topics/rustore_push_qr_link.md`, `docs/topics/rustore_push_contract.md` и код push-подсистемы: универсальный конверт v:2 вместо v:1; проверить при возобновлении.
- [Рефакторинг по архитектуре сервера](./closed/server_architecture_refactoring.md), [Старт](./closed/start.md) — 2026-12-15 затронут общий `pyproject.toml`: intent-filter переведён на `/app/push/link/`; проверить при возобновлении.
- [Камера](./camera.md), [Подключение к mib_server](./mib_server.md), [Синхронизация с контрактом API-server](./closed/api_contract_sync.md), [Рабочие окна модулей](./closed/camera_workspace.md), [Сохранение видео камеры](./closed/save_camera_video.md), [Рефакторинг по архитектуре сервера](./closed/server_architecture_refactoring.md), [Старт](./closed/start.md) — 2026-12-15 затронут общий `docs/decisions.md`: решение об универсальном конверте v:2; проверить при возобновлении.
- _заполняется при пересечении файлов с другими темами_

## Связи
- _заполняется, когда другая тема затронула файлы этой темы_
