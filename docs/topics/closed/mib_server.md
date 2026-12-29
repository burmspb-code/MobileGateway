---
title: Подключение к mib_server
status: closed
created: 2026-12-01
---

## Цель
Подключить MobileGateway к mib_server и использовать его данные/команды в приложении.

## Решено
- Публичный адрес: `https://entry.mibdev.crazedns.ru`; вход — `POST /api/mib/auth/login` с JSON `username`/`password`, здоровье — `GET /api/mib/health`. Порт в публичном URL не указывается.
- Токен `access_token` живёт 30 дней и хранится в `ConnectionSettings.api_token` через `SettingsStore`; отдельное хранилище не нужно.
- Endpoint здоровья зафиксирован константой, поле endpoint удалено из UI и модели; автопроверка убрана, статус обновляется только ручной проверкой.
- На главном экране две карточки: «Тестирование сервера» и «Камера» вместо бывшей «Действия сервера».
- В настройках одно поле адреса: подсказка показывает полный URL входа, а случайно вставленный полный путь автоматически урезается до базы. Токен и таймаут спрятаны в «Дополнительно».

## Сделано
- Реализован вход в `ApiClient.login()` с обработкой 401/422/429, таймаутов и сетевых ошибок; понятная диагностика DNS/SSL/прокси.
- Форма входа в настройках: логин, пароль, кнопка «Войти и получить токен», сохранение токена и строки-состояния.
- Перенесена проверка здоровья на главный экран в карточку «Тестирование сервера»; статус подключения показывает последний результат.
- Адрес в локальном `connection_settings.json` исправлен с устаревшего IP на публичный домен.
- Тесты: 9 зелёных; AST-аудит docstring'ов без пропусков.
- **Пользователь подтвердил: вход в сервер заработал.**
- 2026-12-18 тема взята в работу; `docs/handoff.md` обновлён.

## Блокировка
Нет.

## Итог
Подключение к mib_server работает: вход подтверждён пользователем, токен хранится в `ConnectionSettings.api_token` и живёт 30 дней, проверка здоровья вынесена в карточку «Тестирование сервера». Проверка кнопки на устройстве и сохранения токена после перезапуска не выполнена — при возобновлении начать с неё, затем перейти к серверным действиям камеры. 9 зелёных тестов, AST-аудит docstring'ов без пропусков.

## Файлы
- `src/core/api_client.py`
- `src/core/config.py`
- `src/core/settings_store.py`
- `src/ui/app_shell.py`
- `src/ui/views/home_view.py`
- `src/ui/views/settings_view.py`
- `tests/test_api_client.py`
- `tests/test_settings_store.py`
- `connection_settings.json` (локальный runtime-файл, не в git)
- `docs/decisions.md`
- `docs/topics/closed/mib_server.md`
- `docs/topics/INDEX.md`
- `docs/handoff.md`
- `docs/topics/camera.md`

## Затронутые темы
- [Камера](../camera.md) — 2026-12-01 затронуты общие файлы UI/core (`home_view.py`, `settings_view.py`, `app_shell.py`, `config.py`, `settings_store.py`); проверить при возобновлении.
- [Камера](../camera.md), [Старт](./start.md), [Рефакторинг по архитектуре сервера](./server_architecture_refactoring.md) — 2026-12-18 затронут общий `docs/handoff.md` при выборе темы; проверить при возобновлении.

## Связи
- [Рефакторинг по архитектуре сервера](server_architecture_refactoring.md) — 2026-12-04 затронуты общие служебные файлы `docs/topics/INDEX.md`, `docs/handoff.md`, а также `src/core/api_client.py`, `src/core/config.py`; проверить при возобновлении.
- [Рефакторинг по архитектуре сервера](server_architecture_refactoring.md) — 2026-12-05 изменены `api_client.py`, `config.py`, `app_shell.py`, `home_view.py`, `settings_view.py`: состояние подключения и адаптер health-проверок; проверить при возобновлении.
- [Рефакторинг по архитектуре сервера](server_architecture_refactoring.md) — 2026-12-05 изменён `docs/decisions.md`: добавлено решение о слабой модели Nemotron 3.5 Lightning; проверить при возобновлении.
- [Фиксы подключения модулей](./module_connection_fixes.md) — 2026-12-05 создана тема; общие файлы `api_client.py`, `config.py`, `app_shell.py`, `home_view.py`, `settings_view.py`, `docs/topics/INDEX.md`, `docs/handoff.md`; проверить при возобновлении.
- 2026-12-09 [Синхронизация с контрактом API-server](./api_contract_sync.md): кнопка «Документация» перенесена в заголовок панели модуля (иконка книги `#DC143C`), рабочая кнопка растянута; проверить при возобновлении.
- 2026-12-15 [refactoring_of_notifications](./refactoring_of_notifications.md): в `docs/decisions.md` зафиксировано решение об универсальном конверте v:2; проверить при возобновлении.
- [refactoring_of_notifications](./refactoring_of_notifications.md) — 2026-12-18 затронут общий `docs/handoff.md` при синхронизации агентских файлов; проверить при возобновлении.
- 2026-12-30 [Камера](../camera.md): реализован вариант 1 универсального плеера, затронуты общие `docs/decisions.md`, `src/ui/app_shell.py`; проверить при возобновлении.
- _заполняется, когда другая тема затронула файлы этой темы_
