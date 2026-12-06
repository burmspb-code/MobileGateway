---
title: Рабочие окна модулей
status: active
created: 2026-12-06
---

## Цель
Сделать из панелей модулей полноценные рабочие окна: по нажатию кнопки действия главный экран заменяется окном модуля с кнопками под его API-эндпоинты.

## Решено
- Навигация строится на существующем `AppShell.current_view`/`_render`: добавляется `open_module(name)`, кнопка «Назад» возвращает домой.
- Единый интерфейс окна модуля (`ModuleView`): заголовок, набор действий и область результата.
- Первый этап — камера: статус, список событий, управление профилем (armed/disarmed). Медиа и окно здоровья — следующие этапы.
- Источник действий — гибрид: capabilities плюс действия из ответов (снимок/клип из событий).

## Сделано
- Создана карточка темы и решение зафиксировано в `docs/decisions.md`.
- Фаза 1: добавлена навигация `AppShell.open_module(name)` и `current_view = "module:camera"`; кнопка «Назад» возвращает домой.
- Кнопка панели камеры заменена на «Работа с камерой»; описание осталось раскрывающимся.
- Создано `src/ui/views/camera_view.py`: статус, события (список с заготовками под снимок/клип), управление профилем armed/disarmed.
- `AppShell` получил методы-источники `_camera_status_data`, `_camera_events_data`, `_camera_control_data`; старые обработчики главного экрана переведены на них.
- Тесты: 65 зелёных, `ruff check .` чисто; живой API — статус и 7 событий отрисованы, `RuntimeWarning` нет.

## Блокировка
Нет.

## Следующий шаг
Фаза 2: подключить медиа — снимок и клип из событий, live HLS через `flet_video.Video` с обновлением короткоживущих токенов.

## Файлы
- `src/core/api_client.py`
- `src/ui/app_shell.py`
- `src/ui/views/home_view.py`
- `src/ui/views/camera_view.py`
- `tests/test_app_shell.py`
- `tests/test_module_panels.py`
- `tests/test_camera_view.py`
- `docs/decisions.md`
- `docs/topics/camera_workspace.md`
- `docs/topics/INDEX.md`
- `docs/handoff.md`

## Затронутые темы
- [Рефакторинг по архитектуре сервера](server_architecture_refactoring.md) — общие файлы `api_client.py`, `app_shell.py`, `home_view.py`, `tests/`; проверить при возобновлении.

## Связи
- _заполняется, когда другая тема затронула файлы этой темы_
