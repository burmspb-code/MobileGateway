# Контракт RuStore Push с серверными приложениями

Источник: `C:\My_projects\Daily_Journal\docs\mobilegateway.md` (реализовано сервером 12.12.2026). Действует вместо прежних вариантов с JWT/`/fcm-token/` и фиксированными топиками.

## 1. Принцип работы

- Серверные приложения **не знают push-токены устройств** и не регистрируют их.
- Для пользователя создаётся секретный RuStore-топик (`push_topic`) и код активации.
- В профиле Daily Journal есть два способа подключения: **QR-код** и **ссылка**. Оба несут один и тот же конверт с endpoint, кодом и `sender`; топик в артефакт не кладётся.
- MobileGateway подтверждает код, получает `push_topic` и `sender`, сверяет `sender` с QR/ссылкой и подписывается на топик через RuStore SDK.
- `sender` — ключ канала: имя на кнопке и группировка.
- Успешным сигналом для сервера считается сам ответ `confirm`; приложение **не сообщает** серверу об успехе локальной подписки. Сервер после confirm сам выставляет `fcm_notifications=True`.
- Один код можно использовать на нескольких устройствах — все подписываются на один топик.

## 2. Формат конверта (QR и ссылка)

> Каноническое правило формирования артефактов вынесено в [rustore_push_qr_link.md](rustore_push_qr_link.md). Ниже — сводка для чтения контракта.

```json
{
  "v": 1,
  "action": "push_channel_confirm",
  "kid": "mg1",
  "endpoint": "https://194.58.223.7/users/api/v1/push-channel/confirm/",
  "payload": {
    "code": "djact_a3f9c1...",
    "expires_at": null,
    "sender": "Daily Journal",
    "wait_endpoint": "https://burm-server.com/users/api/v1/push-channel/status/",
    "wait_until": "2026-12-12T16:10:00+00:00",
    "poll_interval_ms": 2500
  },
  "sig": "<base64url(подпись Ed25519)>"
}
```

Подпись считается по каноническому JSON конверта **без поля `sig`**: `json.dumps(envelope_without_sig, sort_keys=True, separators=(",", ":"), ensure_ascii=False)`. Ключ подписи (`kid`) identifies публичный ключ, вшитый в приложение.

Проверки MobileGateway:
- `v == 1`, `action` по whitelist (`push_channel_confirm`);
- подпись `sig` обязательна, проверяется Ed25519 по публичному ключу с `kid` из конверта; при несовпадении канал не создаётся;
- HTTPS и любой хост `endpoint` — **решение пользователя от 2026-12-13**: whitelist хостов снят, это отступление от исходного контракта;
- обязательные `code` и `sender` (непустая строка ≤ 30 символов);
- `expires_at` — сейчас всегда `null`; если задан и истёк, попросить новый QR;
- **`wait_endpoint`, `wait_until`, `poll_interval_ms` игнорировать** — это поля веб-интерфейса; `wait_until` не является сроком действия кода, на `wait_endpoint` приложение не ходит;
- код активации не логировать.

### Второй способ — ссылка

```
https://burm-server.com/users/push-channel/link/?d=<base64url(JSON-конверт)>
```

`d` — канонический JSON (`sort_keys=True`, разделители без пробелов), URL-safe base64 без `=`. Внутри `d` лежит **тот же конверт вместе с `kid` и `sig`**, отдельного протокола и отдельного ключа для ссылки нет. Приложение декодирует `d`, выполняет **те же проверки, включая проверку подписи**, и вызывает тот же обработчик. Отдельного протокола нет. Ссылка и QR несут один код; повторное нажатие «Подключиться» не ротирует канал — ротация только после явного отключения.

## 3. Подтверждение канала

```
POST <endpoint из конверта>
Content-Type: application/json
{"code": "djact_a3f9c1..."}
```

Успех:
```json
{"detail": "Канал подтверждён.", "push_topic": "dj_a3f9c1...", "sender": "Daily Journal"}
```

`sender` из ответа обязан совпадать с `payload.sender` из конверта — иначе канал не создаётся. JWT не нужен. Ошибки: 400 — невалидный/отозванный код; 429 — лимит, повтор с задержкой; 5xx/сеть — экспоненциальная задержка.

## 4. Подписка через SDK

После confirm: `subscribe_topic(push_topic)`. Если у этого `sender` уже был активный канал — сначала `unsubscribe_topic(old_topic)`. При каждой ошибке подписки — локальный повтор и сообщение пользователю; сервер об этом не знает. При каждом запуске — переподписываться на все сохранённые `active` каналы (лечит пропущенный `channel_disabled`).

## 5. Обычный push

```json
{
  "message": {
    "notification": {"title": "Напоминание — Daily Journal", "body": "..."},
    "data": {
      "topic": "dj_a3f9c1...",
      "sender": "Daily Journal",
      "task_id": "123",
      "type": "reminder",
      "deadline": "2026-12-12 14:30",
      "is_late": "0"
    },
    "android": {"ttl": "1h"}
  }
}
```

Все `data` — строки. Канал определяется **только** по `data["topic"]` (поле `from` Flutter-плагин не пробрасывает). Сообщения с неизвестным `topic` или расхождением `sender` игнорируются. Обязательные поля: `topic`, `sender`, `type`, `task_id`; для напоминаний — `deadline`, `is_late`. Дедупликация: `(topic, task_id, deadline)`. TTL — 1 час. Deep link не используется: тап открывает главный экран.

## 6. `channel_disabled`

Data-only, без `notification`:

```json
{
  "message": {
    "data": {
      "type": "channel_disabled",
      "v": "1",
      "topic": "dj_a3f9c1...",
      "sender": "Daily Journal"
    },
    "android": {"ttl": "1h"}
  }
}
```

Принимается только при совпадении `topic` и `sender` с сохранённым каналом. Приложение: полностью удаляет канал и историю, вызывает `unsubscribe_topic`, убирает кнопку из UI. Сервер дополнительно очищает код активации. Сообщений `channel_enabled` нет — возврат только новым подключением.

## 7. Хранение канала

`sender`, `topic`, `accountId`, `status` (`active`), `createdAt`. Код активации после confirm хранить не обязательно.

## 8. Несколько серверных приложений

- Все отправители — в **одном RuStore-проекте** MobileGateway; у каждого свой S2S-токен проекта (только в env сервера).
- `sender` уникален; топики с префиксом по sender (`dj_`, `secondapp_`, …) + hash.
- ~~Новый хост endpoint'а сначала добавляется в whitelist MobileGateway.~~ Отменено решением пользователя 2026-12-13: принимается любой HTTPS-хост.

## 9. Окружение и ошибки SDK

- RuStore установлен и авторизован; проверка через `RuStorePushClient.available()`.
- Android 13+ — разрешение `POST_NOTIFICATIONS`; фоновая работа RuStore — предупреждение, не блокировщик.
- `UnauthorizedException`, `HostAppNotInstalledException`, `SdkIsNotInitializedException` — показывать пользователю; `HostAppBackgroundWorkPermissionNotGranted` — не критично.

## 10. Чек-лист

1. Подключение по QR: `payload.sender = "Daily Journal"`, `expires_at = null`.
2. Confirm вернул `push_topic` и совпадающий `sender`; галочка в браузере выставилась сама.
3. Подключение по ссылке: декодировать `d`, те же проверки, тот же обработчик.
4. Задача с напоминанием на 1–2 минуты → пуш с `data.topic`/`data.sender`, запись в UI.
5. Дедупликация по `(topic, task_id, deadline)`.
6. «Отключить» → `channel_disabled`, канал и история удалены.
7. Повторное подключение → новый QR/топик; старый не работает.
8. Один QR на двух устройствах → оба получают пуши.
9. S2S-токен не светится в QR/логах/приложении.
10. Подпись QR/ссылки недействительна — канал не создаётся, пользователю показывается ошибка.

## 11. Ключи подписи

- Пара Ed25519 генерируется один раз на стороне серверного приложения; образец — `scripts/generate_push_channel_keys.py` в MobileGateway.
- **Приватный ключ** хранится только на сервере в `.env` как `PUSH_CHANNEL_SIGNING_KEY` (base64 PEM), в git и в APK не попадает.
- **Публичный ключ** встраивается в MobileGateway (`src/core/push_channel_keys.py`) и попадает в APK; он не является секретом.
- `kid` в конверте позволяет хранить несколько публичных ключей и ротировать их без слома старых QR. Project ID RuStore и S2S-токен как ключи не используются.
