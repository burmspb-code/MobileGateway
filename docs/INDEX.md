# MobileGateway - Документация

## Общее описание

MobileGateway - мобильное Android-приложение на Python для удалённого взаимодействия с сервером. Приложение использует архитектуру API-server 2.0 с динамической загрузкой модулей.

## Архитектура

### Динамическая модульная система

Приложение автоматически загружает модули с сервера на основе ответа эндпоинта `/api/mib/core/capabilities`. Каждый модуль предоставляет набор возможностей (capabilities), которые отображаются в UI как карточки.

### Поддерживаемые модули

#### Health модуль
- Проверка состояния сервера (entry, nginx, systemd)
- Отчёт о безопасности системы
- Автоматическое определение проблем

#### Camera модуль
- Просмотр статуса камеры
- Список событий детекции
- Доступ к снимкам и видеозаписям
- Управление профилем камеры (armed/disarmed)

## Структура проекта

```
MobileGateway/
├ src/
│   ├── core/
│   │   ├── api_client.py   # API-клиент для работы с сервером
│   │   └── config.py      # Настройки приложения
│   └── ui/
│       ├── app_shell.py   # Основной UI-каркас
│       └── views/
│           ├── home_view.py     # Главный экран с модулями
│           └── settings_view.py  # Настройки подключения
├ tests/                   # Тесты
├ docs/
│   ├── modules/           # Документация модулей
│   └── topics/            # Темы разработки
└ main.py                  # Точка входа
```

## API интеграция

Приложение использует API-server 2.0 с следующими эндпоинтами (базовый адрес — без суффикса `/api`, все пути начинаются с `/api/mib/`; актуальный контракт — `API-server/docs/Мобильное-приложение-камера.md` v1.2):

### Аутентификация и Core API
- `POST /api/mib/auth/login` - долгоживущий `access`-токен
- `GET /api/mib/health` - публичный self-check сервиса
- `GET /api/mib/core/status` - состояние сервиса и счётчики модулей
- `GET /api/mib/core/modules` - каталог модулей (`endpoints`, `panels`, `client_description`, `instructions`)
- `GET /api/mib/core/capabilities` - включённые модули и их панели для клиентского UI
- `GET /api/mib/core/routes` - дерево маршрутов
- `POST /api/mib/core/modules/{name}/enable|disable` - переключатель модуля (после рестарта)

### Health модуль
- `GET /api/mib/health/checks` - список проверок здоровья
- `GET /api/mib/health/checks/{name}` - выполнение проверки
- `GET /api/mib/health/security` - отчёт о безопасности

### Camera модуль
- `GET /api/mib/camera/status` - статус камеры
- `GET /api/mib/camera/events` - события с готовыми URL и media-токеном в query
- `GET /api/mib/camera/events/{id}/snapshot.jpg` - снимок
- `GET /api/mib/camera/events/{id}/clip.mp4` - клип с поддержкой `Range`; длительность, кодек и разрешение сервер не отдаёт — клиент читает их из MP4-контейнера (`src/core/media_info.py`)
- `GET /api/mib/camera/live/token` - короткоживущий `hls`-токен
- `GET /api/mib/camera/live/info` - параметры забронированного потока и `playlist_url`
- `GET /api/mib/camera/live/hls/playlist.m3u8`, `.../segment.ts` - медиа-плейлист и сегменты (только по токену в query)
- `POST /api/mib/camera/control` - управление камерой (`armed`/`disarmed`)

Рабочая последовательность live: `/live/token` → `/live/info` → плеер по абсолютному `playlist_url`. На live и медиа лимит 60 req/мин не действует; `hls`- и `media`-токены нельзя использовать для обычных API-вызовов. Параметры видео в окне камеры показываются только при включённой галочке «Параметры видео».

## Текущий статус

### ✅ Завершено
- Базовый каркас приложения
- Интеграция с API-server 2.0
- Динамическая загрузка модулей
- Реализация Health модуля
- Реализация Camera модуля
- Тестирование функциональности
- Документация модулей

### 🔄 В процессе
- Финальная интеграция и тестирование

### 📋 Планируется
- Сборка релизного APK-файла

## Разработка

### Рабочий процесс

Проект следует правилам, описанным в:
- `AGENTS.md` - правила для агентов
- `docs/topics/INDEX.md` - реестр тем разработки
- `docs/trusted-device-instruction.md` - требование привязки push-канала к доверенному device_id пользователя
- `docs/push-link-requirements-daily-journal.md` - требование к deep link подключения push-канала для Daily Journal
- `docs/rustore-notification-channel-requirements.md` - требование к `notification.channel_id` и полям push через RuStore
- `docs/notification-permission-policy.md` - политика однократного запроса `POST_NOTIFICATIONS` и включения всех параметров канала уведомлений

### Тестирование

Все тесты запускаются командой:
```bash
poetry run pytest tests/ -v
```

Тесты покрывают:
- API-клиент (v1 и v2)
- UI компоненты
- Модули health и camera
- Систему настроек

## Запуск приложения

### Локальный запуск
```bash
poetry run flet run main.py
```

### Запуск на Android
```bash
poetry run flet run --android main.py
```

## Лицензия

Проект находится в разработке.