---
title: Синхронизация с контрактом API-server (декабрь 2026)
status: active
created: 2026-12-07
---

## Цель
Привести MobileGateway к актуальному контракту API-server 2.0: `/live/info`, `/core/capabilities`, `client_description` и обработка ошибок live.

## Решено
- Рабочая последовательность live: `GET /camera/live/token` → `GET /camera/live/info` → плеер по `playlist_url`; прямые `/live/main.m3u8` и `/live/sub.m3u8` остаются только для отладки.
- Панели и карточки строятся по `/api/mib/core/capabilities`, а не по несуществующему массиву `capabilities` в ответе `/core/modules`; счётчики модулей берутся из полей `endpoints` и `panels`.
- Пользовательское описание модуля берётся из `client_description`; `instructions` — текст README и остаётся в раскрывающемся блоке документации.
- При `503` на live плеер не открывается, показывается причина и планируется повтор; при `401` обновляются токен и плейлист.
- Медиа для сохранения запрашивается по готовому URL из `/events` с media-токеном в query; для `Range` клиент ориентируется на `Content-Range`.

## Сделано
- Добавлены `get_capabilities()` и разбор реальных полей `/core/modules` (`endpoints`, `panels`, `client_description`); панели и счётчики теперь строятся по актуальному контракту.
- Live открывается через `/camera/live/info`: плеер получает готовый `playlist_url`, параметры потока берутся из ответа сервера; прямой вызов мастер-плейлиста остался в клиенте только для отладки.
- Добавлены отдельные ошибки `LiveStreamUnavailableError` (503) и `LiveTokenExpiredError` (401); при `503` плеер не открывается и поток повторяется через 2 с, при `401` запрашивается новый токен.
- Пользовательское описание модуля берётся из `client_description`; `instructions` вынесен в раскрывающийся блок «Документация».
- Сохранение снимка и клипа идёт по готовым URL из `/events` с media-токеном в query через `get_camera_media()`.
- Обновлены `docs/INDEX.md`, тесты API-клиента, каркаса, панелей и окна камеры. `ruff check .` — чисто, `pytest` — 94 теста.
- 2026-12-07 создана карточка темы, реестр, handoff, решение в `docs/decisions.md` и связи с двумя затронутыми темами.
- 2026-12-07 исправлена регрессия главного экрана: карточки и кнопки отдельных эндпоинтов больше не создаются, остаются только панели модулей и краткая сводка; `get_capabilities()` остался в API-клиенте, но больше не запрашивается каркасом.
- 2026-12-07 исправлен замок охраны при входе в окно камеры: `refresh_indicator()` теперь восстанавливает состояние кнопки из `profile`, а не только индикатор камеры.
- 2026-12-07 параметры видео скрыты до включения галочки «Параметры видео»; при воспроизведении клипа длительность, кодек и разрешение читаются клиентом из MP4 (`src/core/media_info.py`).
- 2026-12-08 кнопка «Клип» отключается после нажатия; шестерёнка настроек подключения скрыта в окнах камеры и здоровья.

## Блокировка
нет

## Следующий шаг
Проверить на живом сервере и устройстве: `/live/info` для main/sub, открытие плеера по `playlist_url`, `503` при выключенном потоке, клипы с `Range`, снимки и `/control`.

## Файлы
- `src/core/api_client.py`
- `src/core/config.py`
- `src/core/media_info.py`
- `src/ui/app_shell.py`
- `src/ui/views/camera_view.py`
- `src/ui/views/home_view.py`
- `tests/test_api_client_v2.py`
- `tests/test_app_shell.py`
- `tests/test_camera_view.py`
- `tests/test_camera_module.py`
- `tests/test_media_info.py`
- `tests/test_module_panels.py`
- `docs/INDEX.md`
- `docs/decisions.md`
- `docs/topics/INDEX.md`
- `docs/handoff.md`

## Затронутые темы
- [Рефакторинг по архитектуре сервера](server_architecture_refactoring.md) — общие файлы `api_client.py`, `config.py`, `app_shell.py`, `home_view.py`, тесты и документация; проверить при возобновлении.
- [Рабочие окна модулей](closed/camera_workspace.md) — общие файлы `api_client.py`, `app_shell.py`, `camera_view.py`, тесты; проверить при возобновлении.

## Связи
- _заполняется, когда другая тема затронула файлы этой темы_
