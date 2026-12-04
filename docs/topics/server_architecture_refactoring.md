---
title: Рефакторинг по архитектуре сервера
status: active
created: 2026-12-04
---

## Цель
Привести структуру MobileGateway к архитектуре сервера, с которым приложение взаимодействует.

## Решено
_пока не принято_

## Сделано
- Расширён API-клиент: добавлены методы для работы с API-server 2.0 (`get_core_status`, `get_modules_info`, `get_routes`, `enable_module`, `disable_module`, `get_media_token`)
- Добавлены модели данных: `ModuleInfo`, `Capability`, `ModuleStatus`
- Обновлён UI: динамические панели на основе `/api/mib/core/capabilities` вместо статичных карточек
- Добавлена информация о модулях в экран настроек
- Реализована автоматическая загрузка capabilities при подключении
- Созданы тесты для нового функционала

## Блокировка
Нет.

## Следующий шаг
Реализовать конкретные модули (health, camera) с их возможностями, заменить заглушки на реальные вызовы API.

## Файлы
- `src/core/api_client.py`
- `src/core/config.py`
- `src/ui/app_shell.py`
- `src/ui/views/home_view.py`
- `src/ui/views/settings_view.py`
- `tests/test_api_client_v2.py`
- `docs/topics/server_architecture_refactoring.md`
- `docs/topics/INDEX.md`
- `docs/handoff.md`

## Затронутые темы
- [Камера](camera.md) — 2026-12-04 затронуты общие служебные файлы `docs/topics/INDEX.md`, `docs/handoff.md`, а также `src/ui/views/home_view.py`, `src/ui/views/settings_view.py`; проверить при возобновлении.
- [Подключение к mib_server](mib_server.md) — 2026-12-04 затронуты общие служебные файлы `docs/topics/INDEX.md`, `docs/handoff.md`, а также `src/core/api_client.py`, `src/core/config.py`; проверить при возобновлении.

## Связи
- _заполняется, когда другая тема затронула файлы этой темы_
