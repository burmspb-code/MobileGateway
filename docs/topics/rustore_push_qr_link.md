# Конверт подключения к push-каналу v4 (в MobileGateway)

Полная спецификация для провайдеров: `C:\My_projects\MIB_server\docs\push-channel-envelope-v4.md`.
Ниже — правила, по которым MobileGateway разбирает и проверяет конверт.

**Принцип:** QR/ссылка — открытый подписанный тикет с TTL 170 секунд. В нём нет
кода активации, `sender` и `push_topic`. Identity-сервис в момент подключения
не вызывается: приложение проверяет подписи локально вшитым root-ключом.

## 1. Поля конверта

```json
{
  "v": 4,
  "action": "push_channel_confirm",
  "provider": "daily_journal",
  "endpoint": "https://journal.mibdev.crazedns.ru/users/api/v1/push-channel/confirm/",
  "request_id": "<случайная строка, >= 128 бит энтропии>",
  "expires_at": "2026-12-15T18:10:00Z",
  "cert": {
    "provider": "daily_journal",
    "kid": "dj-sign-1",
    "pub_key": "<base64url Ed25519>",
    "expires_at": "2027-12-15T00:00:00Z"
  },
  "cert_sig": "<подпись cert root-ключом>",
  "sig": "<подпись конверта ключом провайдера>"
}
```

Проверки `parse_envelope()` / `parse_link()`:

- `v == 4`, `action == push_channel_confirm`, endpoint HTTPS;
- `request_id` непустой, `expires_at` в будущем и не длиннее 170 секунд;
- `cert.provider == provider`, `cert_sig` проверяется вшитым root-ключом;
- `sig` проверяется `cert.pub_key` и покрывает весь конверт, включая `cert` и `cert_sig`.

## 2. Подтверждение

MobileGateway отправляет на `endpoint` из тикета proof: `request_id`, `device_id`,
удостоверение устройства, `timestamp`, `nonce`, `sig` ключом устройства из Keystore.
Ответ провайдера подписан его ключом и содержит `provider`, `push_topic`, `sender`.
Приложение проверяет подпись ответа ключом из `cert.pub_key`, сохраняет канал с
`providerId`, `sender`, `topic` и подписывается через RuStore SDK.

## 3. Сообщения

В `data` обязательны `topic`, `task_id`, `type`; `sender` не обязателен — имя берётся
из сохранённой записи канала. `source`, `deadline`, `is_late` и неизвестные поля
сохраняются и отображаются. Дедупликация по `(topic, task_id, deadline)`.
`channel_disabled` приходит data-only с `topic` и `provider`.

## 4. Чек-лист

1. `v == 4`, обе подписи действительны, сертификат принадлежит провайдеру.
2. TTL заявки ≤ 170 сек.
3. `endpoint` HTTPS и доступен.
4. Ответ подтверждения подписан ключом провайдера и содержит топик и имя.
5. Тестовый push пришёл в канал и отобразился на панели.
