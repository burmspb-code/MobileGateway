---
title: Рефакторинг по архитектуре сервера
status: closed
created: 2026-12-04
---

## Цель
Привести структуру MobileGateway к архитектуре сервера, с которым приложение взаимодействует.

## Решено
- Кнопки обновления модулей на обоих экранах блокируются при отсутствии адреса или токена; состояние синхронизируется через `AppShell._has_connection()`.
- Ruff настроен под проект через `pyproject.toml` (набор `E4, E7, E9, F, I, UP`).
- Команды `/o/*` хранятся в git; источник истины — `_agent-kit`.
- Слабая модель команд — Nemotron 3.5 Lightning (`neuralgate/nvidia/nemotron-3.5-lightning:free`); требует `NEURALGATE_API_KEY` на сервере OpenCode. Доступна резервная `zai/glm-4.7-flash` через `/o/model-weak`.

## Сделано
- Расширён API-клиент: добавлены методы для работы с API-server 2.0 (`get_core_status`, `get_modules_info`, `get_routes`, `enable_module`, `disable_module`, `get_media_token`)
- Добавлены модели данных: `ModuleInfo`, `Capability`, `ModuleStatus`
- Обновлён UI: динамические панели на основе `/api/mib/core/capabilities` вместо статичных карточек
- Добавлена информация о модулях в экран настроек
- Реализована автоматическая загрузка capabilities при подключении
- Созданы тесты для нового функционала
- Исправлена кнопка «Обновить модули»: удалён мёртвый дубль `set_connection_summary` в `home_view.py`, кнопка блокируется без подключения и разблокируется в `finally`
- Состояние кнопки и карточки в `SettingsView` сведено к методу `update_connection_state`
- Адаптер `_format_health_check_result` понимает `HealthCheck`; результаты действий показываются в UI вместо `print`
- Тесты кнопок переписаны под реальное поведение; `ruff check .` и `pytest` проходят
- Удалён неактуальный эксперимент AIHubMix (`mozg`)
- Исправлена нормализация базового адреса: хвост `/api` больше не удваивается в путях запросов; медиа-токен не дублирует префикс; пути ядра используют константы `config.py`
- Таймаут подключения по умолчанию увеличен до 20 секунд
- После сканирования главный экран показывает предварительные панели найденных модулей; кнопка «Описание» раскрывает документацию модуля, «Установить» пока заглушка
- Синхронизированы наработки из `_agent-kit`: слабая модель заменена на Nemotron 3.5 Lightning, провайдер NeuralGate добавлен в `opencode.json`, обновлены все команды `/o/*` и документация набора
- 2026-12-06 выполнено `/o/update`: универсальные файлы и команды `/o/*` синхронизированы из `_agent-kit`, добавлена команда `/o/one-model`; проектные данные не перезаписывались, локальный выбор моделей сохранён.
- 2026-12-15 по `/o/start` синхронизированы универсальные файлы из `_agent-kit`: обновлены `AGENTS.md`, `docs/workflow.md`, `КОМАНДЫ.md`, `ИНСТРУКЦИЯ.md` и команды `/o/*`, добавлена `/o/model-info`; `.gitignore` содержит все отрицания глобальных исключений, локальный выбор слабой модели сохранён.

## Блокировка
Слабая модель Nemotron требует валидный `NEURALGATE_API_KEY` на сервере OpenCode: без него slash-команды (`/o/finish`, `/o/start`, `/o/topics` и др.) падают с `Invalid API key`. Сценарии можно выполнять в текущей сессии на основной модели или переключить резервную модель (`/o/model-weak`).

## Следующий шаг
Подключить кнопку «Установить» в панели модуля к API установки, затем проверить обе кнопки на устройстве.

## Итог
Клиент приведён к архитектуре API-server 2.0: динамические панели по `/api/mib/core/capabilities`, методы ядра и медиа-токены, адаптер `HealthCheck`, нормализация базового адреса и понятная диагностика подключения. Кнопки обновления модулей блокируются без подключения, тесты переписаны под реальное поведение; `ruff check .` и `pytest` проходят. 2026-12-15 агентские файлы синхронизированы с `_agent-kit`, локальный выбор слабой модели сохранён. Тема закрыта.

## Файлы
- `src/core/api_client.py`
- `src/core/config.py`
- `src/core/settings_store.py`
- `src/ui/app_shell.py`
- `src/ui/views/home_view.py`
- `src/ui/views/settings_view.py`
- `tests/test_api_client.py`
- `tests/test_api_client_v2.py`
- `tests/test_module_button_control.py`
- `tests/test_module_panels.py`
- `pyproject.toml`
- `docs/decisions.md`
- `docs/topics/server_architecture_refactoring.md`
- `docs/topics/INDEX.md`
- `docs/handoff.md`
- `AGENTS.md`
- `docs/workflow.md`
- `КОМАНДЫ.md`
- `ИНСТРУКЦИЯ.md`
- `.opencode/commands/o/*.md`

## Затронутые темы
- [Камера](camera.md) — 2026-12-04 затронуты общие служебные файлы `docs/topics/INDEX.md`, `docs/handoff.md`, а также `src/ui/views/home_view.py`, `src/ui/views/settings_view.py`; проверить при возобновлении.
- [Подключение к mib_server](./mib_server.md) — 2026-12-04 затронуты общие служебные файлы `docs/topics/INDEX.md`, `docs/handoff.md`, а также `src/core/api_client.py`, `src/core/config.py`; проверить при возобновлении.
- [Камера](camera.md) — 2026-12-05 затронуты `src/ui/views/home_view.py`, `src/ui/views/settings_view.py`, `src/ui/app_shell.py`; проверить при возобновлении.
- [Подключение к mib_server](./mib_server.md) — 2026-12-05 затронуты `src/core/api_client.py`, `src/core/config.py`, `src/ui/app_shell.py`, `src/ui/views/home_view.py`, `src/ui/views/settings_view.py`; проверить при возобновлении.
- [Камера](camera.md) — 2026-12-05 изменён `docs/decisions.md`: решение о слабой модели Nemotron 3.5 Lightning; проверить при возобновлении.
- [Сохранение видео камеры](save_camera_video.md) — 2026-12-14 затронуты общие `docs/topics/INDEX.md`, `docs/handoff.md`, `docs/decisions.md`; проверить при возобновлении.
- [Подключение к mib_server](./mib_server.md) — 2026-12-05 изменён `docs/decisions.md`: решение о слабой модели Nemotron 3.5 Lightning; проверить при возобновлении.

## Связи
- [Фиксы подключения модулей](./module_connection_fixes.md) — 2026-12-05 создана тема; общие файлы `api_client.py`, `config.py`, `app_shell.py`, `home_view.py`, `settings_view.py`, `docs/topics/INDEX.md`, `docs/handoff.md`; проверить при возобновлении.
- [Фиксы подключения модулей](./module_connection_fixes.md) — 2026-12-05 изменён `home_view.py`: описание модуля раскрывается текстовым блоком; проверить при возобновлении.
- [Фиксы подключения модулей](./module_connection_fixes.md) — 2026-12-06 затронуты `api_client.py` и `app_shell.py`: срок токена в часах, устранён дубль сообщения; проверить при возобновлении.
- [Фиксы подключения модулей](./module_connection_fixes.md) — 2026-12-06 закрыта; проверить при возобновлении.
- [Рабочие окна модулей](./camera_workspace.md) — 2026-12-06 затронуты `api_client.py`, `app_shell.py`, `home_view.py`, `tests/`; проверить при возобновлении.
- [Синхронизация с контрактом API-server](./closed/api_contract_sync.md) — 2026-12-07 затронуты `api_client.py`, `config.py`, `app_shell.py`, `home_view.py`, тесты и документация; проверить при возобновлении.
- 2026-12-09 [Синхронизация с контрактом API-server](./closed/api_contract_sync.md): кнопка «Документация» перенесена в заголовок панели модуля (иконка книги `#DC143C`), рабочая кнопка растянута; обновлены тесты панелей; проверить при возобновлении.
- [Старт](./closed/start.md) — 2026-12-15 затронуты `AGENTS.md`, `docs/workflow.md`, `КОМАНДЫ.md`, `ИНСТРУКЦИЯ.md` при синхронизации с `_agent-kit`; проверить при возобновлении.
- 2026-12-15 [refactoring_of_notifications](./refactoring_of_notifications.md): в `docs/decisions.md` зафиксировано решение об универсальном конверте v:2; проверить при возобновлении.
- 2026-12-15 [refactoring_of_notifications](./refactoring_of_notifications.md): затронут `pyproject.toml` — intent-filter deep-link переведён на `/app/push/link/`; проверить при возобновлении.
- [refactoring_of_notifications](./refactoring_of_notifications.md) — 2026-12-18 затронуты универсальные `AGENTS.md`, `docs/workflow.md`, `КОМАНДЫ.md`, `ИНСТРУКЦИЯ.md`, `.opencode/commands/o/*.md` и `docs/handoff.md` при синхронизации с `_agent-kit`; локальный выбор моделей сохранён; проверить при возобновлении.
- [mib_server](./mib_server.md) — 2026-12-18 затронут общий `docs/handoff.md` при выборе темы; проверить при возобновлении.
- 2026-12-30 [Камера](../camera.md): реализован вариант 1 универсального плеера, затронуты общие `docs/decisions.md`, `src/ui/app_shell.py`; проверить при возобновлении.
- _заполняется, когда другая тема затронула файлы этой темы_
