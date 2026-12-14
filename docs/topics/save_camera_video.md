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
- Решение зафиксировано в `docs/decisions.md` (2026-12-14).

## Сделано
_пока ничего — реализация после фиксации решения_

## Блокировка
Нужна проверка на устройстве: на Android 11+ прямой `mkdir` в публичное хранилище может быть запрещён scoped storage — тогда структура уйдёт в резервный корень. Для публичного доступа в следующей итерации потребуется MediaStore/плагин.

## Следующий шаг
Собрать APK, проверить появление базовых папок и папок модулей, затем решить, добавлять ли MediaStore и сохранение медиа.

## Файлы
- `docs/topics/save_camera_video.md`
- `docs/topics/INDEX.md`
- `docs/handoff.md`
- `docs/decisions.md`

## Затронутые темы
- [Рефакторинг по архитектуре сервера](./server_architecture_refactoring.md) — общие `docs/handoff.md`, `docs/topics/INDEX.md`, `docs/decisions.md`.

## Связи
- _заполняется, когда другая тема затронула файлы этой темы_
