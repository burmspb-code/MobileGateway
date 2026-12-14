# Правило формирования QR-кода и ссылки для подключения к Push-каналу MobileGateway

СПЕЦИФИКАЦИЯ ДЛЯ СЕРВЕРНОГО ПРИЛОЖЕНИЯ · версия конверта `v = 1` · действие `push_channel_confirm`

Этот файл — единственное место, где описано, как серверное приложение обязано
формировать QR-код и ссылку подключения к подписке на топики MobileGateway.
MobileGateway проверяет ровно те же правила при приёме артефакта. Контракт
обмена, подтверждения и доставки сообщений — [rustore_push_contract.md](rustore_push_contract.md),
состояние реализации — [rustore_push.md](rustore_push.md).

## 1. Общий конверт

QR-код и ссылка несут **один и тот же конверт**. Отдельного протокола,
отдельного кода и отдельной подписи для ссылки нет.

```json
{
  "v": 1,
  "action": "push_channel_confirm",
  "kid": "mg1",
  "endpoint": "https://<доступный-https-хост>/users/api/v1/push-channel/confirm/",
  "payload": {
    "code": "djact_<секретный-код>",
    "expires_at": null,
    "sender": "Daily Journal",
    "wait_endpoint": "https://<хост>/users/api/v1/push-channel/status/",
    "wait_until": "2026-12-13T16:10:00+00:00",
    "poll_interval_ms": 2500
  },
  "sig": "<base64url(подпись Ed25519)>"
}
```

Обязательные поля конверта:

| Поле | Правило |
|---|---|
| `v` | всегда `1` |
| `action` | всегда `push_channel_confirm` |
| `kid` | идентификатор ключа подписи; сейчас `mg1` |
| `endpoint` | абсолютный URL confirm-эндпоинта, только `https://`, хост любой |
| `payload.code` | непустой секретный код активации; в логи не попадает |
| `payload.sender` | непустая строка ≤ 30 символов; ключ канала в MobileGateway |
| `payload.expires_at` | сейчас `null`; код многоразовый до явной ротации |
| `sig` | подпись Ed25519 канонического JSON без поля `sig` |

Поля `wait_endpoint`, `wait_until`, `poll_interval_ms` — **только для веб-профиля**.
Они не являются сроком действия кода; MobileGateway их игнорирует и на
`wait_endpoint` не ходит. Топик (`push_topic`) и S2S-токен в артефакт не кладутся:
топик выдаётся ответом confirm, S2S-токен остаётся только на сервере.

## 2. Каноническая сериализация

И QR, и ссылка, и подпись используют **одну и ту же** сериализацию:

```python
json.dumps(envelope, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
```

Ключи сортируются, пробелы не добавляются, Unicode не экранируется. Любое
отклонение (другой порядок ключей, пробелы, `"\\u..."` вместо символов) ломает
подпись — MobileGateway посчитает артефакт недействительным.

## 3. Подпись Ed25519

1. Взять конверт **до** добавления `sig` (с полем `kid`).
2. Посчитать канонический JSON по правилу раздела 2 и закодировать в UTF-8.
3. Подписать эти байты приватным Ed25519-ключом сервера.
4. Закодировать подпись в URL-safe base64 **без завершающих `=`** и положить
   в `sig`.

```python
signed = dict(envelope)
signed["kid"] = "mg1"
message = json.dumps(signed, sort_keys=True, separators=(",", ":"),
                     ensure_ascii=False).encode("utf-8")
signed["sig"] = urlsafe_b64encode(private_key.sign(message)).decode("ascii").rstrip("=")
```

Ключи:

- приватный ключ — только на сервере, в `.env` как `PUSH_CHANNEL_SIGNING_KEY`
  (base64 PEM); в git и в APK не попадает;
- публичный ключ вшит в MobileGateway (`src/core/push_channel_keys.py`), не секрет;
- `kid` позволяет ротировать ключи, не ломая старые QR; Project ID RuStore и
  S2S-токен в качестве ключей подписи **не используются**.

Образец генерации пары: `scripts/generate_push_channel_keys.py` в MobileGateway.

## 4. QR-код

В QR-код кодируется **сырой канонический JSON конверта** (не base64!),
включая `kid` и `sig`:

```python
data = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
qr.add_data(data)
```

Рекомендуемые параметры qrcode: `ERROR_CORRECT_M`, `box_size=10`, `border=4`.
Код активации является частью подписанного конверта, но MobileGateway не показывает его в интерфейсе и не пишет в логи.

## 5. Ссылка

```
https://<хост>/users/push-channel/link/?d=<base64url(JSON-конверт)>
```

`d` — канонический JSON **того же конверта вместе с `kid` и `sig`**, закодированный
в URL-safe base64 без `=`:

```python
data = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
d = urlsafe_b64encode(data.encode("utf-8")).decode("ascii").rstrip("=")
url = f"{link_url}?d={d}"
```

MobileGateway декодирует `d`, проверяет подпись и вызывает тот же обработчик,
что и для QR. Ссылка работает и из поля ввода, и как deep link.

## 6. Повторное подключение и ротация

- QR и ссылка несут один код; повторное нажатие «Подключиться» **не ротирует**
  канал и не меняет топик.
- Ротация (новый `code` и новый `push_topic`) — только после явного отключения
  канала.
- Один код можно использовать на нескольких устройствах: все подписываются на
  один топик.
- Подпись недействительна (нет `sig`, чужой `kid`, испорченные байты) — канал не
  создаётся, пользователю показывается ошибка подключения.

## 7. Чек-лист перед выдачей артефакта

1. `v == 1`, `action == "push_channel_confirm"`, `kid` совпадает с вшитым ключом.
2. `endpoint` — доступный HTTPS-хост (проверить DNS и порт 443; hostname из
   конверта должен резолвиться).
3. `payload.sender` непустой и ≤ 30 символов, `payload.code` не логируется.
4. `sig` посчитан по каноническому JSON без `sig`, base64url без `=`.
5. QR кодирует сырой JSON; ссылка кодирует base64url(JSON) в `d`.
6. Тестовое подтверждение и тестовый push через топик прошли на устройстве.
