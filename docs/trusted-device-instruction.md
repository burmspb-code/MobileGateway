# Доверенное устройство в MobileGateway: требование разработчику клиента

Дата: 17.12.2026 · статус: в разработке — устройство регистрируется автоматически по ключу сборки, `device_id` пользователь вводит в Daily Journal вручную

Документ для разработчика MobileGateway. Серверная часть описана в `Daily_Journal/docs/trusted-device-instruction.md`, формат конверта — в `MIB_server/docs/push-channel-envelope-v4.md`, фоновая регистрация устройства — в `MIB_server/docs/identity-service-build-key.md`.

## 1. Цель и угроза

Мошенник, перехвативший QR, может подтвердить его со своего устройства и подписаться на `push_topic` жертвы. Защита: пользователь явно вводит в Daily Journal `device_id` своего телефона; Daily Journal принимает подтверждение только от этого устройства.

MobileGateway не меняет криптографию конверта v4: QR остаётся подписанным, `endpoint` берётся из QR. Задача клиента — корректно показать свой `device_id` пользователю и понятно отобразить ошибку подтверждения.

## 2. Принятые решения

1. **Вариант A**: QR подписан провайдером, `cert`/`cert_sig` и `sig` остаются; `endpoint` внутри QR защищён подписью. Pinning адреса в клиенте **не делается**.
2. В Daily Journal — одно поле `trusted_device_id` на аккаунт; формат `dev_[0-9a-f]{32}` остаётся прежним, генерация `device_id` в MobileGateway **не меняется** (`IdentityStore` уже создаёт `dev_<uuid4.hex>`).
3. Push в RuStore по умолчанию неактивен; подписка происходит только после успешного подтверждения.
4. Ротация канала в Daily Journal — на снятии/постановке галочки подписки; при смене `device_id` без снятия галочки ротация не делается, но QR, сгенерированный до смены, перестаёт подтверждаться.
5. Ошибки показываются пользователю как есть: `403 device_not_allowed` → «Устройство не доверенное».

## 3. Что уже работает в MobileGateway и НЕ меняется

- `src/core/push_channel.py`: `parse_link()` / `parse_envelope()` проверяют `v=4`, TTL ≤170 с, `cert.provider == provider`, `cert_sig` вшитым root-ключом, `sig` ключом `cert.pub_key`. Проверено на боевом сертификате `dj-sign-1` (`PARSE_OK`).
- `src/core/identity.py`: `IdentityClient.confirm_channel()` собирает proof `{request_id, device_id, identity, timestamp, nonce}`, подписывает его канонический JSON ключом устройства, отправляет на `envelope.endpoint`, проверяет подпись ответа ключом `cert.pub_key`, сверяет `provider` и `request_id`.
- `src/core/push_channels.py`: `ChannelService.connect()` сохраняет канал `(provider, topic, sender)` и подписывается через RuStore SDK.
- `ChannelService.handle_message()` при `channel_disabled` удаляет канал по `topic` + `provider`.
- Хранение удостоверения и ключа — приватное (`IdentityStore`, `DeviceKeys`).

## 4. Что нужно изменить в MobileGateway

### 4.1. Показать `device_id` пользователю

Карточка «Устройство и связывание» удалена. ID устройства и кнопка «Скопировать ID устройства» перенесены в «Служебные действия»:

- значение берётся из `IdentityClient.device_id`;
- формат `dev_[0-9a-f]{32}` не трогать;
- текст остаётся выделяемым (`selectable=True`), плюс кнопка копирует значение через нативный сервис `Clipboard` (`src/core/clipboard.py`, Dart-шаблон и MethodChannel `ru.mib.mobilegateway/clipboard`);
- рядом подсказка: «Укажите этот ID в Daily Journal, которое запрашивает push-канал».

Ручное поле кода регистрации и кнопка «Привязать устройство» удалены: при первом запуске `IdentityClient.ensure_identity()` вызывает `/identity/enroll-by-build-key` и сохраняет удостоверение без участия пользователя. `AppShell` обновляет ID при открытии настроек и после регистрации.

### 4.2. Структурная обработка ошибок подтверждения

Сейчас `IdentityClient._request_url()` при HTTP ≥400 выбрасывает `IdentityError("Identity-сервис вернул HTTP 403")` — текст `detail` теряется. Нужно:

1. В `_request_url()` разбирать JSON ошибки `{"error": "<код>", "detail": "<текст>"}` и сохранять оба значения в исключении. Рекомендуется отдельный класс:

```python
"""Ошибка запроса с кодом и текстом от сервера."""
class IdentityRequestError(IdentityError):
    def __init__(self, code: str, detail: str, status: int):
        """Сохраняет код, текст и HTTP-статус ответа."""
        super().__init__(detail or code)
        self.code = code
        self.detail = detail
        self.status = status
```

2. В `confirm_channel()` не перетирать `detail` при retry — повторять только 429/5xx, как сейчас.
3. В `ChannelService.connect()` пробрасывать `IdentityRequestError.code`/`.detail` в `ChannelConfirmError` без потери текста.
4. В `AppShell._connect_envelope()` уже есть `show_push_error(str(error))` — передавать туда `detail` как есть (решение 5).

### 4.3. Таблица сообщений для пользователя

| Код от Daily Journal | HTTP | Что показывать |
|---|---|---|
| `device_not_allowed` | 403 | «Устройство не доверенное» |
| `identity_mismatch` | 403 | «Удостоверение выдано другому устройству» |
| `device_id_required` | 400 | «Сначала укажите device_id в настройках Daily Journal» |
| `already_used` | 409 | «Заявка уже использована» |
| `expired` | 400 | «Срок заявки истёк» |
| `unknown_request` | 404 | «Неизвестная заявка» |

Если сервер вернул неизвестный код — показывать его `detail` как есть, без выдуманного текста.

### 4.4. Проверка перед подтверждением

`confirm_channel()` уже проверяет наличие удостоверения: «Устройство не зарегистрировано в identity-сервисе». Оставить как есть. Дополнительно убедиться, что `identity["device_id"] == self.device_id` — сервер всё равно проверит, но ранняя проверка даёт понятную ошибку без лишнего запроса.

### 4.5. Что НЕ делать

- Не убирать проверки `cert_sig` и `sig` из `push_channel.py`.
- Не фиксировать `endpoint` в коде — он подписан и берётся из конверта.
- Не менять формат proof: сервер ждёт `request_id`, `device_id`, `identity`, `timestamp`, `nonce`, `sig`.
- Не подписываться на топик до успешного ответа подтверждения.
- Не логировать `device_id`, `sig`, топик и содержимое удостоверения.

## 5. Тесты для MobileGateway

- Парсер принимает боевой конверт v4 с `cert`/`cert_sig` провайдера `dj-sign-1` (`PARSE_OK`, уже проверено).
- `parse_envelope()` отклоняет подменённый `endpoint` (нарушен `sig`) и подменённый `cert` (нарушен `cert_sig`).
- `confirm_channel()` с ответом 403 `device_not_allowed` поднимает ошибку с detail «Устройство не доверенное».
- `confirm_channel()` с 429/5xx повторяет запрос; с 403/404/409 — не повторяет.
- `ChannelService.connect()` сохраняет канал и вызывает подписку RuStore только после успешной проверки.
- `channel_disabled` удаляет канал по `topic` + `provider`.
- В настройках отображается `device_id` формата `dev_[0-9a-f]{32}` как выделяемый текст (`selectable=True`).

`ruff check .` и `poetry run pytest -q` — зелёные перед коммитом.

## 6. Согласование с разработчиком Daily Journal

- Daily Journal добавляет поле `trusted_device_id`, привязывает `request_id` к аккаунту и сверяет `identity.device_id == proof.device_id == user.trusted_device_id`.
- Daily Journal возвращает структурированные ошибки из раздела 4.3.
- Daily Journal по умолчанию держит push выключенным и ротирует канал на галочке.
- Identity Service вызывается один раз при первом запуске (`POST /identity/enroll-by-build-key`); в момент проверки конверта и удостоверения он не нужен. Новый эндпоинт описан в `MIB_server/docs/identity-service-build-key.md`.

На Android 9 Keystore не поддерживает Ed25519 (`no such algorithm: Ed25519 for provider AndroidKeyStore`). При именно этой ошибке `DeviceKeys` использует запасной путь: ключ генерируется в Python и хранится в приватном `device_key_fallback.json` внутри sandbox приложения; протокол и сервер не меняются.

## 7. Чек-лист приёмки

1. Пользователь видит свой `device_id` в MobileGateway и копирует его в Daily Journal.
2. QR сканируется, обе подписи конверта проходят проверку.
3. При подтверждении с доверенного устройства — канал подключён, подписка RuStore активна.
4. При подтверждении с чужого устройства — ошибка «Устройство не доверенное», подписки нет.
5. Повторное сканирование того же QR — «Заявка уже использована».
6. После снятия галочки в Daily Journal приходит `channel_disabled`, канал исчезает из приложения.
7. После повторной постановки галочки — новый QR, новый топик, старый канал удалён.
