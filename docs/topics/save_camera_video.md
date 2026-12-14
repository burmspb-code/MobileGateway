---
title: Сохранение видео камеры
status: active
created: 2026-12-14
---

## Цель
Подготовить структуру папок на устройстве для будущего сохранения фото и видео камеры, а также логов и событий модулей.

## Решено
- Приложение владеет только корнем `MobileGateway` и базовыми папками `Documents/MobileGateway/logs/app/` и `tmp/`.
- Каждый модуль сам регистрирует свои папки через `storage_paths.register(module_id, kinds)`; жёсткого списка модулей в проекте нет.
- Схема «тип → модуль» без дублей: `Movies/MobileGateway/<module>`, `Pictures/MobileGateway/<module>`, `Documents/MobileGateway/logs/<module>` и `events/<module>`.
- Секреты (`shared_prefs`, `push_channels.json`) остаются во внутреннем хранилище и в публичную схему не попадают.
- Все модули из каталога сервера видны на главном экране сразу; неподключённые — серые с одной кнопкой «Подключить», состояние подключения хранится приватно в `InstalledModulesStore`.
- `storage_paths.register()` вызывается только по явному действию «Подключить», а не при запуске.
- Решение зафиксировано в `docs/decisions.md` (2026-12-14).

## Сделано
- Добавлен `src/core/storage_paths.py`: корень из переменных проекта, реестр зарегистрированных модулей, `register/path/unregister`, валидация `module_id` и откат в приватный корень.
- `ensure_base_dirs()` вызывается при запуске в `main.py` — создаются только `logs/app/` и `tmp/`.
- `CameraView` и `HealthView` объявляют `STORAGE_KINDS`; автоматическая регистрация в `did_mount()` убрана.
- Добавлены тесты `tests/test_storage_paths.py`; `ruff check .` и `pytest` проходят.

## Блокировка
Папки модуля появятся только после нажатия «Подключить» — при старте создаются только базовые. Нужна проверка на устройстве: на Android 11+ прямой `mkdir` в публичное хранилище может быть запрещён scoped storage — тогда структура уйдёт в резервный корень. Для публичного доступа в следующей итерации потребуется MediaStore/плагин.

## Следующий шаг
Реализовать `InstalledModulesStore`, серые карточки модулей и кнопку «Подключить»; затем собрать APK и проверить папки на устройстве.

## Файлы
- `docs/topics/save_camera_video.md`
- `docs/topics/INDEX.md`
- `docs/handoff.md`
- `docs/decisions.md`
- `src/core/storage_paths.py`
- `main.py`
- `src/ui/views/camera_view.py`
- `src/ui/views/health_view.py`
- `tests/test_storage_paths.py`

## Затронутые темы
- [Рефакторинг по архитектуре сервера](./server_architecture_refactoring.md) — общие `docs/handoff.md`, `docs/topics/INDEX.md`, `docs/decisions.md`.

## Связи
- _заполняется, когда другая тема затронула файлы этой темы_
