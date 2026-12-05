---
title: Фиксы подключения модулей
status: active
created: 2026-12-05
---

## Цель
Исправить ошибки подключения и загрузки модулей в MobileGateway при работе через API-server 2.0.

## Решено
- Тема создана 2026-12-05 по запросу пользователя как отдельная от рефакторинга архитектуры сервера.
- До изменения кода зафиксировать конкретные симптомы и шаги воспроизведения: какой модуль, какой эндпоинт, текст ошибки.

## Сделано
- Создана карточка темы и добавлена в реестр.

## Блокировка
Нужны конкретные симптомы: какие модули не подключаются, при каком действии и с какой ошибкой.

## Следующий шаг
Получить от пользователя симптомы/лог, воспроизвести проблему и определить участок в `ApiClient` или панелях модулей.

## Файлы
- `src/core/api_client.py`
- `src/core/config.py`
- `src/ui/app_shell.py`
- `src/ui/views/home_view.py`
- `src/ui/views/settings_view.py`
- `docs/topics/module_connection_fixes.md`
- `docs/topics/INDEX.md`
- `docs/handoff.md`

## Затронутые темы
- [Рефакторинг по архитектуре сервера](server_architecture_refactoring.md) — 2026-12-05 создана тема по фиксам подключения модулей; общие файлы `api_client.py`, `config.py`, `app_shell.py`, `home_view.py`, `settings_view.py`, `docs/topics/INDEX.md`, `docs/handoff.md`; проверить при возобновлении.
- [Подключение к mib_server](mib_server.md) — 2026-12-05 создана тема по фиксам подключения модулей; общие файлы `api_client.py`, `config.py`, `app_shell.py`, `home_view.py`, `settings_view.py`, `docs/topics/INDEX.md`, `docs/handoff.md`; проверить при возобновлении.
- [Камера](camera.md) — 2026-12-05 создана тема по фиксам подключения модулей; общие файлы `api_client.py`, `config.py`, `app_shell.py`, `home_view.py`, `settings_view.py`, `docs/topics/INDEX.md`, `docs/handoff.md`; проверить при возобновлении.

## Связи
- _заполняется, когда другая тема затронула файлы этой темы_
