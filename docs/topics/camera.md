---
title: Камера
status: active
created: 2026-11-28
---

## Цель
Пошагово добавить работу с камерой в MobileGateway; шаг 1 — кнопка-заглушка.

## Решено
- Кнопка «Камера» расположена в карточке «Действия сервера»; по нажатию показывается заглушка, реальное действие — шаг 2.
- Кнопка растянута на ширину карточки через `horizontal_alignment=ft.CrossAxisAlignment.STRETCH` у внутреннего `Column`.
- Docstring для каждой новой функции/метода/property и класса — общее правило: `docs/INDEX.md`, глобальный `AGENTS.md`, `_agent-kit/AGENTS.md`.
- 2026-12-29 для ошибки «Не удалось воспроизвести видео» на Android 9 выбран и реализован вариант 1: тонкая обёртка над текущим `flet_video` с программным декодированием (`hwdec=no`), проверкой кодеков устройства и фолбэком на экономный поток; серверное перекодирование и VLC не выбираем. Логирование добавлено на всех этапах открытия live, включая `e.data` из `_video_error`.

## Сделано
- Шаг 1: на главный экран добавлена кнопка «Камера» в карточке «Действия сервера». По нажатию показывается текст-заглушка.
- Ревью кода: расставлены docstring во всех функциях, методах и классах `main.py` и `src/`.
- Ревью: удалено мёртвое предупреждение в `SettingsView.revert()` — текст попадал в скрытый экран настроек сразу после перехода на главную.
- Закреплено общее правило docstring для новых функций: в `docs/INDEX.md` (этот проект), в глобальном `AGENTS.md` (все проекты) и в `_agent-kit/AGENTS.md` (новые проекты); решение записано в `docs/decisions.md`.
- 2026-12-29 реализован вариант 1 универсального плеера: `CodecProbe` (нативный `MediaCodecList` через `MethodChannel`), `hwdec=no` в `fv.VideoConfiguration`, фолбэк с `main` на `sub` при ошибке плеера и сквозное логирование этапов live в `app.jsonl` (без токенов в URL); `ruff check .` — чисто, `pytest` — 220 тестов.
- 2026-12-30 добавлен патч `patch_flet_video_orientation()` в `scripts/prepare_push.py`: полноэкранный режим плеера остаётся в портретной ориентации вместо принудительного ландшафта `media_kit_video`; `ruff check .` — чисто, `pytest` — 221 тест.
- 2026-12-30 собран APK `build/apk/mobilegateway.apk` (84,2 МБ), `check_push_build.py` — все проверки пройдены; пользователь подтвердил тестирование на устройстве (плеер и портретный полный экран).
- 2026-12-30 добавлен `CameraView.stop_live()`, вызываемый из `AppShell._render()` при уходе с экрана камеры: live-поток, плейер и задача обновления HLS-токена останавливаются, чтобы не расходовать батарею в фоне; `pytest` — 231 тест.

## Блокировка
Нет.

## Следующий шаг
Шаг 2: уточнить и реализовать действие кнопки (сейчас заглушка). По новой просьбе пользователя; закрыть тему через `/o/close`.

## Файлы
- `src/ui/views/home_view.py`
- `src/ui/app_shell.py`
- `src/ui/views/settings_view.py`
- `src/core/config.py`
- `src/core/api_client.py`
- `src/core/settings_store.py`
- `src/core/app_log.py`
- `src/core/codec_probe.py`
- `src/ui/views/camera_view.py`
- `scripts/prepare_push.py`
- `scripts/build_apk.py`
- `scripts/codec_probe_service.dart.tpl`
- `tests/test_codec_probe.py`
- `tests/test_camera_view.py`
- `tests/test_build_apk.py`
- `main.py`
- `docs/INDEX.md`
- `docs/decisions.md`
- `docs/topics/INDEX.md`
- `docs/topics/camera.md`
- `docs/topics/closed/start.md`
- `docs/topics/closed/step_2.md`
- `docs/handoff.md`

## Затронутые темы
- [Реализация шага №2](closed/step_2.md) — 2026-11-28 затронуты общие файлы UI/core: кнопка «Камера» и docstring; проверить при возобновлении.
- [Старт](closed/start.md) — 2026-11-28 уточнены правила проекта и решение в `docs/INDEX.md`, `docs/decisions.md`; проверить при возобновлении.
- 2026-12-30 [camera_module](camera_module.md), [Синхронизация с контрактом API-server (декабрь 2026)](closed/api_contract_sync.md), [Рабочие окна модулей](closed/camera_workspace.md), [Разработка GUI](closed/gui.md), [Подключение к mib_server](closed/mib_server.md), [Фиксы подключения модулей](closed/module_connection_fixes.md), [refactoring of notifications](closed/refactoring_of_notifications.md), [Push-уведомления через RuStore](closed/rustore_push.md), [Сохранение видео камеры](closed/save_camera_video.md), [Рефакторинг по архитектуре сервера](closed/server_architecture_refactoring.md), [Старт](closed/start.md), [Реализация шага №2](closed/step_2.md), [health_module](health_module.md), [Пользовательский интерфейс](user_interface.md) — затронуты общие `main.py`, `src/ui/app_shell.py`, `docs/decisions.md`, `scripts/prepare_push.py` и др. при реализации варианта 1 универсального плеера; проверить при возобновлении.

## Связи
- [Подключение к mib_server](closed/mib_server.md) — 2026-12-01 затронуты общие файлы UI/core (`home_view.py`, `settings_view.py`, `app_shell.py`, `config.py`, `settings_store.py`); проверить при возобновлении.
- [Рефакторинг по архитектуре сервера](server_architecture_refactoring.md) — 2026-12-04 затронуты общие служебные файлы `docs/topics/INDEX.md`, `docs/handoff.md`, а также `src/ui/views/home_view.py`, `src/ui/views/settings_view.py`; проверить при возобновлении.
- [Рефакторинг по архитектуре сервера](server_architecture_refactoring.md) — 2026-12-05 изменены `home_view.py`, `settings_view.py`, `app_shell.py`: иерархия кнопок обновления; проверить при возобновлении.
- [Рефакторинг по архитектуре сервера](server_architecture_refactoring.md) — 2026-12-05 изменён `docs/decisions.md`: добавлено решение о слабой модели Nemotron 3.5 Lightning; проверить при возобновлении.
- [Фиксы подключения модулей](module_connection_fixes.md) — 2026-12-05 создана тема; общие файлы `api_client.py`, `config.py`, `app_shell.py`, `home_view.py`, `settings_view.py`, `docs/topics/INDEX.md`, `docs/handoff.md`; проверить при возобновлении.
- 2026-12-09 [Синхронизация с контрактом API-server](closed/api_contract_sync.md): кнопка «Документация» перенесена в заголовок панели модуля (иконка книги `#DC143C`), рабочая кнопка растянута; проверить при возобновлении.
- 2026-12-15 [refactoring_of_notifications](closed/refactoring_of_notifications.md): в `docs/decisions.md` зафиксировано решение об универсальном конверте v:2; проверить при возобновлении.
- [refactoring_of_notifications](closed/refactoring_of_notifications.md) — 2026-12-18 затронут общий `docs/handoff.md` при синхронизации агентских файлов; проверить при возобновлении.
- [mib_server](closed/mib_server.md) — 2026-12-18 затронут общий `docs/handoff.md` при выборе темы; проверить при возобновлении.
- 2026-12-30 [Пользовательский интерфейс](user_interface.md): затронуты общие `main.py`, `src/ui/app_shell.py`, `scripts/prepare_push.py`, `docs/decisions.md` при обработке аппаратной кнопки «Назад»; проверить при возобновлении.
- 2026-12-30 [Пользовательский интерфейс](user_interface.md): `AppShell._render()` останавливает live-поток при уходе с экрана камеры (`src/ui/views/camera_view.py`, `docs/decisions.md`); проверить при возобновлении.
- 2026-12-30 [Пользовательский интерфейс](user_interface.md): затронуты общие `src/ui/app_shell.py`, `main.py`, `scripts/prepare_push.py`, `docs/decisions.md` при реализации фоновых уведомлений и FGS; проверить при возобновлении.
- _заполняется, когда другая тема затронула файлы этой темы_
