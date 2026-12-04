# Модуль Camera

Модуль camera отвечает за работу с камерой: просмотр статуса, событий и управление профилем.

## Возможности модуля

### Статус камеры

Получение текущего состояния камеры:
- Профиль работы (armed/disarmed)
- Онлайн/офлайн статус
- FPS камеры
- Качество соединения
- Состояние обнаружения

### События камеры

Просмотр событий детекции:
- Список событий с временной меткой
- Тип объекта (person, car, etc.)
- Уверенность детекции
- Наличие снимка и клипа

### Управление камерой

Смена профиля работы камеры:
- armed - режим охраны
- disarmed - режим без охраны

## API методы

### get_camera_status(settings)

Получает статус камеры.

**Параметры:**
- `settings` - ConnectionSettings с настройками подключения

**Возвращает:** Словарь со статусом камеры

### get_camera_events(settings, limit=20)

Получает события камеры.

**Параметры:**
- `settings` - ConnectionSettings с настройками подключения
- `limit` - Максимальное количество событий (по умолчанию 20)

**Возвращает:** Список событий

### get_camera_snapshot(settings, event_id)

Получает снимок с камеры.

**Параметры:**
- `settings` - ConnectionSettings с настройками подключения
- `event_id` - ID события

**Возвращает:** Байты изображения (JPEG)

### get_camera_clip(settings, event_id, range_header=None)

Получает клип с камеры.

**Параметры:**
- `settings` - ConnectionSettings с настройками подключения
- `event_id` - ID события
- `range_header` - Заголовок Range для частичной загрузки

**Возвращает:** Байты видео (MP4)

### control_camera(settings, profile)

Управляет камерой (смена профиля).

**Параметры:**
- `settings` - ConnectionSettings с настройками подключения
- `profile` - Новый профиль ("armed" или "disarmed")

**Возвращает:** Словарь с результатом управления

## Обработка ошибок

- При успешном запросе возвращается статус 200
- При неверном токене возвращается ошибка 401
- При превышении лимита запросов возвращается ошибка 429
- При отсутствии ресурса возвращается ошибка 404
- При неверных данных возвращается ошибка 422

## Пример использования

```python
from src.core.api_client import ApiClient

client = ApiClient()

# Получение статуса камеры
status = await client.get_camera_status(settings)
print(f"Профиль: {status['profile']}, Онлайн: {status['camera_online']}")

# Получение событий
events = await client.get_camera_events(settings, limit=10)
for event in events:
    print(f"Событие: {event['label']} в {event['time']}")

# Управление камерой
result = await client.control_camera(settings, "disarmed")
print(f"Профиль изменён на: {result['profile']}")
```