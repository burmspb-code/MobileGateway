---
title: Push-уведомления через RuStore
status: closed
created: 2026-12-10
---

## Цель
Добавить в MobileGateway приём и отображение системных push-уведомлений через сервис RuStore (аналог FCM), работающий в РФ без Google.

## Решено
- Доставка идёт через RuStore и приложения экосистемы VK; Google Play Services и Firebase не участвуют.
- Package name приложения — `ru.mib.mobilegateway` (совпадает с приложением в Консоли RuStore).
- Flutter-плагин `flutter_rustore_push ^7.6.0`; Project ID хранится локально в `rustore_local.json` и в git не коммитится.
- API-server на этапе тестирования не меняется: отправка идёт из Консоли RuStore по push-токену.
- Нажатие на уведомление всегда открывает приложение на главный экран и добавляет сообщение в карточку «Уведомления»; маршрутизация по модулям и deep link не используются (отправителем может быть что угодно).
- Дальнейшая доставка планируется через **топики RuStore**: приложения-отправители публикуют в свои топики, MobileGateway подписывается только на нужные. Прямого обмена между Daily_Journal и MobileGateway нет.
- Daily_Journal не регистрируется в RuStore как отдельное приложение: он использует project_id и S2S-токен push-проекта MobileGateway. S2S-токен хранится только на сервере.

## Сделано
- 2026-12-10 создана тема, добавлена в реестр, handoff переведён на неё.
- Подключён Flutter-плагин и Flutter-зависимости в `pyproject.toml`.
- Добавлен Python-сервис `src/core/push.py` с событиями токена, сообщения, ошибок и диагностики.
- Добавлены шаблон `scripts/rustore_push_service.dart.tpl`, генератор `scripts/prepare_push.py`, проверки `scripts/check_push_build.py` и демо `scripts/push_ui_demo.py`.
- Главный экран показывает карточку «Уведомления» с токеном, диагностикой и последними сообщениями; `ruff check .` — чисто, `pytest` — 106 тестов.
- 2026-12-10 собран APK `build/apk/mobilegateway.apk` (71,4 МБ), `applicationId = ru.mib.mobilegateway`, extension зарегистрирован. Плагин `flutter_rustore_push` требовал Java/Kotlin JVM 17 — исправление вынесено в `scripts/prepare_push.py` (патч build.gradle плагина в локальном pub-кэше).
- 2026-12-10 добавлена иконка `assets/icon.png` 512×512, непрозрачная, создаётся `scripts/make_app_icon.py`; она же используется как launcher-иконка APK.
- Требования RuStore к медиа: иконка 512×512 png/jpg до 3 МБ без прозрачных краёв; скриншоты обязательны, минимум 3 на тип устройства, png/jpg до 3 МБ, рекомендуется 16:9.
- 2026-12-11 получен Project ID, записан в локальный конфиг и в AndroidManifest; APK пересобран. Push-проект создан в Консоли RuStore, сервисный токен создан.
- 2026-12-11 после выдачи RuStore разрешения на фоновую работу (`HostAppBackgroundWorkPermissionNotGranted`) токен получен (`token-ok`) и **тестовый push успешно доставлен** из Консоли RuStore.
- 2026-12-11 временные кнопки «Копировать токен» и «Копировать диагностику» удалены из UI и тестов; токен остаётся выделяемым.
- 2026-12-12 исправлена регистрация сервиса при сохранённом подключении: `Push` создаётся до `AppShell`, события буферизуются до готовности UI (иначе при запуске сетевых задач сервис не доходил до Dart и диагностика была пустой).
- 2026-12-12 после исправления повторный тест из Консоли RuStore прошёл успешно: токен получен, push доставлен при сохранённом подключении к API-server.
- 2026-12-11 подготовлены 3 скриншота 1080×1920 в `screenshots/` (`01_home.png`, `02_messages.png`, `03_modules.png`) через `scripts/make_screenshots.py`.
- 2026-12-12 обсуждена схема с несколькими топиками: по одному топику на приложение-отправитель (например, `daily_journal`), подписка на нужные топики на стороне MobileGateway.
- 2026-12-12 реализован план QR-каналов: `src/core/push_channel.py` (парсер QR/ссылки с whitelist хостов и игнорированием полей веб-профиля), `src/core/channel_store.py` (каналы и история в `push_channels.json`), `src/core/push_channels.py` (confirm без JWT с повторами, подписки, маршрутизация по `data["topic"]`, дедупликация, `channel_disabled`), `src/core/qr_scanner.py` и Dart-шаблон `scripts/qr_scanner_service.dart.tpl`.
- Карточка «Уведомления» показывает индикатор каналов, кнопку «Подключиться по QR-коду», поле и кнопку «Подключиться по ссылке» под ней, кнопки отправителей с историей и «Отписаться». Ссылка с `d` работает и из поля, и как deep link; оба пути идут через один обработчик. `PushMessageEvent` пробрасывает `data` из Dart.
- Диагностика дополнена статусами `qr-detected`, `link-detected`, `qr-invalid`, `confirm-ok`, `topic-subscribe`, `topic-ok`, `channel-disabled`, `channel-removed`; флаг фоновой работы RuStore не блокирует приложение.
- 2026-12-12 `ruff check .` — чисто, `pytest` — 148 тестов (парсер, хранилище, confirm, дедупликация, UI и связка QR/ссылки с карточкой). Собран APK `build/apk/mobilegateway.apk` (88,0 МБ, добавлен `cryptography` для проверки подписи) с `mobile_scanner`, разрешениями камеры/уведомлений, расширениями RuStore Push, QR-сканера, буфера обмена и flet_video; `check_push_build.py` — все проверки пройдены.
- 2026-12-12 сборка зависала из-за недоступных локально `pub.dev` и `pypi.org`; рабочие зеркала — `PUB_HOSTED_URL=https://mirrors.tuna.tsinghua.edu.cn/dart-pub` и `PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple`. Порядок: `flet build apk` (сгенерировать шаблон) → `prepare_push.py` (вписать расширения push/QR) → повторный `flet build apk` без перегенерации шаблона.
- 2026-12-13 QR и ссылка подписываются Ed25519: в конверт добавляются `kid` и `sig`, приложение проверяет подпись публичным ключом из `src/core/push_channel_keys.py` до confirm. Ключевая пара создана `scripts/generate_push_channel_keys.py`: приватный ключ только на сервере в `PUSH_CHANNEL_SIGNING_KEY`, публичный вшит в APK. Ссылка несёт тот же подписанный конверт внутри `d`, отдельной подписи нет. В диагностике выводятся `kid` и статус проверки подписи.
- 2026-12-13 по прямому указанию пользователя whitelist хостов снят: `parse_envelope()` и `parse_link()` принимают любой HTTPS-хост (проверки HTTPS, пути и полей конверта сохранены). Это отступление от контракта зафиксировано в `docs/topics/rustore_push_contract.md` и `docs/decisions.md`. Текущий VPS `194.58.223.7` недоступен извне, а `burm-server.com` не резолвится, поэтому рабочий QR всё равно требует доступного HTTPS-хоста на сервере.
- 2026-12-13 для отладки добавлены кнопка «Копировать диагностику» (сервис `src/core/clipboard.py` и Dart `scripts/clipboard_service.dart.tpl`) и вывод расшифровки QR/ссылки в журнал: версия, action, endpoint, sender, expires_at. Код активации в журнале и буфере заменён на `<скрыт>`; журнал увеличен до 30 строк.
- 2026-12-12 первая проверка на устройстве: QR распознан, но confirm падает с `[Errno 7] No address associated with hostname`. Проверка показала: `burm-server.com` в публичном DNS отсутствует (NXDOMAIN), а Daily_Journal по умолчанию кладёт в QR `PUSH_CHANNEL_BASE_URL=https://burm-server.com`. IP из контракта `194.58.223.7:443` с наших сетей недоступен; `entry.mibdev.crazedns.ru` доступен, но его `/users/api/v1/push-channel/confirm/` отдаёт 404. Исправление — на стороне сервера: указать действительно доступный HTTPS-хост confirm в `PUSH_CHANNEL_BASE_URL` и пересоздать QR; если хост новый — сначала добавить его в whitelist MobileGateway. В приложении добавлен вывод хоста endpoint в диагностику и понятное сообщение при DNS-ошибке.
- Проверка на устройстве по чек-листу раздела 10 контракта и тестовый пуш из консоли RuStore — выполнены 2026-12-13, итог ниже.
- 2026-12-13 итог проверки на устройстве: после запуска через VPN сервер стал доступен, подписка по QR/ссылке подключилась, тестовое сообщение через топик пришло. Причиной прежних сбоев была недоступность сервера (DNS/IP), а не логика приложения; этап QR-каналов и подписки считается завершённым.
- 2026-12-13 правило формирования QR-кода и ссылки вынесено в отдельный файл `docs/topics/rustore_push_qr_link.md` (канонический JSON, подпись Ed25519, `d` для ссылки, чек-лист выдачи).
- 2026-12-13 по просьбе пользователя переработана панель уведомлений: вместо прямой кнопки QR и всегда видимого поля ссылки одна кнопка «Подписаться» раскрывает «По QR-коду» и «По ссылке»; кнопки подписанных приложений раскрывают их историю и кнопку «Отписаться». При вводе ссылки рядом с «Подключиться» есть кнопка «Отмена», возвращающая к первоначальному виду. `ruff check .` — чисто, `pytest` — 151 тест; пересборку APK не запускали.
- 2026-12-13 по просьбе пользователя удалена вся отладочная диагностика и получение push-токена в интерфейсе: из `Push` убраны `PushTokenEvent`, `PushStatusEvent`, `get_token()`, из `ChannelService` — статус-колбэк, из UI — журнал этапов, вывод расшифровки QR/ссылки, токен и кнопка «Копировать диагностику». Сервисы `src/core/clipboard.py` и `scripts/clipboard_service.dart.tpl` удалены. Dart-сервис больше не запрашивает токен и не шлёт heartbeat; подписка работает только через топики. `ruff check .` — чисто, `pytest` — 147 тестов; пересборку APK не запускали.
- 2026-12-26 обновлён `scripts/make_screenshots.py` под актуальный UI: демо-каналы, подключённое состояние и четвёртый снимок `screenshots/04_main.png` (1080×1920); снимки для RuStore пересозданы.

## Блокировка
Нет технической блокировки. Push стабильно доставляется как без подключения, так и с сохранённым подключением к API-server.

## План реализации (QR-каналы)
Контракт: [rustore_push_contract.md](rustore_push_contract.md). Новый план заменяет прежние варианты с JWT/`/fcm-token/` и со списком `push_topics.json`. Тестовый пуш из консоли RuStore оставляем до отдельной команды; токен и отладочный журнал в UI не показываем.

1. **QR-сканер.** Подключить `mobile_scanner ^7.5.1` через `[tool.flet.flutter.pubspec.dependencies]`, разрешение камеры через `[tool.flet.android.permission]`. Сделать Flet-extension с control `QrScanner` и событием `on_detected` (распознанный текст). В Python — обёртка `src/core/qr_scanner.py` и вызов на главном экране.
2. **Парсер конверта.** `src/core/push_channel.py`: dataclass+валидатор (`v == 1`, `action` по whitelist `push_channel_confirm`, HTTPS и хост из `194.58.223.7` / `burm-server.com`, обязательные `code` и `sender` ≤ 30 символов, проверка `expires_at`). Поля `wait_endpoint`, `wait_until`, `poll_interval_ms` **игнорировать** — они для веб-профиля; `wait_until` не срок действия кода. Код активации не логировать. Тесты на ПК.
3. **Второй способ подключения — ссылка.** URL `https://burm-server.com/users/push-channel/link/?d=...`: декодировать `d` (канонический JSON, URL-safe base64 без `=`), выполнить те же проверки конверта и тот же обработчик. Ссылка и QR несут один код; повторное подключение не ротирует канал.
4. **Confirm.** `POST <endpoint>` с `{"code": ...}` через `httpx.AsyncClient`, без JWT. Обработка 400/429/5xx с экспоненциальной задержкой. Ответ: `push_topic` + `sender`; `sender` обязан совпадать с конвертом, иначе канал не создаётся. Сервер сам выставляет `fcm_notifications=True`; приложение не сообщает об успехе локальной подписки.
5. **Хранилище каналов.** Локальный JSON (gitignored): `sender`, `topic`, `accountId`, `status`, `createdAt`. При confirm: если у этого `sender` уже был канал — `unsubscribe_topic` старого; затем `subscribe_topic` нового. При каждом запуске переподписывать все `active`.
6. **Сообщения.** Пробросить `data` из Dart в `PushMessageEvent`: `topic`, `sender`, `task_id`, `type`, `deadline`, `is_late`. Канал определяется только по `data["topic"]`; сообщения с неизвестным топиком или расхождением `sender` игнорируются. История по каналам, дедупликация по `(topic, task_id, deadline)`. Data-only `channel_disabled` — без системного пуша, удалить канал и историю, отписаться.
7. **UI карточки «Уведомления».** Индикатор как у подключения: зелёный — есть активный канал, красный — активных нет, серый — нет данных. Кнопка «Подписаться» раскрывает два способа: «По QR-коду» и «По ссылке»; последняя открывает поле ввода и кнопку «Подключиться» (обработка `d`, в том числе deep link). Ниже — динамические кнопки с названиями приложений (`sender` из QR/ответа confirm). Нажатие на кнопку приложения раскрывает список полученных от него уведомлений и кнопку «Отписаться»; повторное нажатие сворачивает историю. «Отписаться» → `unsubscribe_topic` + полное удаление канала и истории. Возврат канала — только новое подключение (QR или ссылка).
8. **Диагностика.** Статусы: `qr-detected`, `link-detected`, `qr-invalid`, `confirm-ok`, `topic-subscribe`, `topic-ok`, `channel-disabled`, `channel-removed`, ошибки SDK.
9. **Окружение.** Проверка доступности RuStore через `available()`, `POST_NOTIFICATIONS` только для Android 13+, фоновая работа RuStore — предупреждение, не блокировщик.
10. **Проверка.** Сначала моками на ПК (парсер QR/ссылки, confirm, хранилище, dedup), затем по чек-листу раздела 10 контракта на устройстве; отдельно — тестовый пуш из консоли RuStore.

Серверная часть (Daily Journal) уже реализована по `docs/topics/rustore_push_contract.md`: QR и ссылка с `sender`, confirm с `sender`, `data` с `topic`/`sender`, `channel_disabled` с `topic`/`sender`, уникальные префиксы топиков, автоматическая установка `fcm_notifications=True`.

## Файлы
- `pyproject.toml`
- `main.py`
- `src/core/push.py`
- `src/ui/views/notifications_view.py`
- `scripts/rustore_push_service.dart.tpl`
- `scripts/qr_scanner_service.dart.tpl`
- `src/core/push_channel.py`
- `src/core/push_channel_keys.py`
- `scripts/generate_push_channel_keys.py`
- `tests/signing.py`
- `src/core/channel_store.py`
- `src/core/push_channels.py`
- `src/core/qr_scanner.py`
- `scripts/prepare_push.py`
- `scripts/check_push_build.py`
- `scripts/push_ui_demo.py`
- `scripts/make_app_icon.py`
- `assets/icon.png`
- `tests/test_push_channel.py`
- `tests/test_channel_store.py`
- `tests/test_push_channels.py`
- `tests/test_channel_ui_flow.py`
- `scripts/make_screenshots.py`
- `screenshots/01_home.png`
- `screenshots/02_messages.png`
- `screenshots/03_modules.png`
- `screenshots/04_main.png`
- `docs/topics/rustore_push.md`
- `docs/topics/rustore_push_contract.md`
- `docs/topics/rustore_push_qr_link.md`

## Затронутые темы
- [Рефакторинг по архитектуре сервера](server_architecture_refactoring.md) — общие `docs/topics/INDEX.md`, `docs/decisions.md`, `docs/handoff.md`; проверить при возобновлении.

## Связи
- 2026-12-15 [refactoring_of_notifications](./refactoring_of_notifications.md): `docs/topics/rustore_push_qr_link.md` и `docs/topics/rustore_push_contract.md` переписаны под универсальный конверт v:2 (provider, реестр, root-подпись); проверить при возобновлении.
- 2026-12-15 [refactoring_of_notifications](./refactoring_of_notifications.md): код переведён на конверт v:2 — реестр провайдеров, `source`/`extra`, generic fallback, `providerId`, общий путь `/app/push/link/`; 201 тест; проверить при возобновлении.
- 2026-12-29 [Пользовательский интерфейс](../user_interface.md): `scripts/make_screenshots.py` использует обновлённый `src/ui/views/notifications_view.py` и `src/ui/views/home_view.py` для демонстрации каналов и состояния подключения; проверить при возобновлении.
- 2026-12-30 [Камера](../camera.md): реализован вариант 1 универсального плеера, затронуты общие `main.py`, `scripts/prepare_push.py`; проверить при возобновлении.
- _заполняется, когда другая тема затронула файлы этой темы_
