# Инструкция по отправке push-уведомлений в MobileGateway через RuStore Push (Daily Journal и другие сервисы)

Кому: разработчикам Daily Journal и других сервисов, отправляющих push в MobileGateway через RuStore Push API.  
От: MobileGateway. Дата: 2026-12-31.  
Контракт канала: `docs/topics/rustore_push_contract.md`.  
Официальная документация RuStore:
- [Отправка push-уведомлений (API)](https://www.rustore.ru/help/sdk/push-notifications/send-push-notifications)
- [Отправка push-уведомлений по топикам (API)](https://www.rustore.ru/help/sdk/push-notifications/topic-notifications)
- [Push SDK для Kotlin/Java](https://www.rustore.ru/help/sdk/push-notifications/kotlin-java/7-1-0)

## Главное изменение

**`channel_id` указывается только в `message.android.notification.channel_id`, а не в `message.notification`.**  
В `message.notification` поддерживаются только поля `title`, `body`, `image`; поле `channel_id` там не поддерживается и API молча игнорирует его (запрос возвращает HTTP 200, но уведомление уходит в канал по умолчанию).

Значение: **`mg_notifications`**.

Дополнительно: `message.android.ttl` задаётся в формате duration (`"3600s"`), а не `"1h"`.

## Куда отправлять

Для рассылки по подписанному топику (основной сценарий):

```
POST https://vkpns-topics.rustore.ru/v1/projects/{project_id}/topics/{topic}/publish
Authorization: Bearer {ss_token}
Content-Type: application/json
```

Для отправки по конкретному push-токену:

```
POST https://vkpns.rustore.ru/v1/projects/{project_id}/messages:send
Authorization: Bearer {ss_token}
Content-Type: application/json
```

## Обычное push-уведомление (напоминание, рабочее событие)

```json
{
  "message": {
    "notification": {
      "title": "Напоминание — Daily Journal",
      "body": "Задача «...» истекает через 10 минут"
    },
    "android": {
      "ttl": "3600s",
      "notification": {
        "channel_id": "mg_notifications"
      }
    },
    "data": {
      "topic": "dj_a3f9c1...",
      "provider": "daily_journal",
      "type": "reminder",
      "task_id": "123",
      "source": "daily_journal",
      "event_id": "evt_42",
      "deadline": "2026-12-12 14:30",
      "is_late": "0"
    }
  }
}
```

Ограничения по полям:

| Поле | Допустимые значения | Примечание |
|---|---|---|
| `message.notification.title` | string | **Обязательно**: без `title` SDK не покажет уведомление |
| `message.notification.body` | string | Текст уведомления |
| `message.notification.image` | string (URL) | Опционально, изображение ≤ 1 МБ |
| `message.android.notification.channel_id` | `"mg_notifications"` | **Обязательно** для всех уведомлений с `notification` |
| `message.android.ttl` | duration, например `"3600s"` | `"1h"` — неверный формат; без поля по умолчанию 7 дней |
| `message.data` | `map[string]string` | Все ключи и значения — только строки; максимум 4096 байт на всё сообщение |

Если секция `message.android.notification` присутствует, Topics API **обязательно требует в ней `title` и `body`** (иначе `HTTP 400 BAD_REQUEST: message.android.notification: title is a required field, ... body is a required field`, и уведомление не приходит даже в шторку). Поэтому `title`/`body` дублируются в обеих секциях, а в `android.notification` добавляется `channel_id`. Если указать в `android.notification` один `channel_id`, сервер отклонит публикацию.

## Служебные сообщения (`channel_disabled` и другие)

Data-only, **без** секций `notification` и `android`:

```json
{
  "message": {
    "data": {
      "type": "channel_disabled",
      "v": "1",
      "topic": "dj_a3f9c1...",
      "provider": "daily_journal"
    },
    "android": {"ttl": "3600s"}
  }
}
```

Правило валидации `message` (по документации RuStore):
- если `message.data` непустое — сообщение валидно, `notification` и `android` могут отсутствовать;
- если `message.data` нет — обязателен `notification` (в `message.notification` или `message.android.notification`).

Важно:
- числа, булевы значения и вложенные объекты в `data` передавать **строками** (`"15445"`, а не `15445`; JSON-объект — экранированной строкой), иначе API вернёт `INVALID_ARGUMENT`;
- `channel_disabled` принимается только при совпадении `topic` и `provider` с сохранённым каналом;
- дедупликация в клиенте по `(topic, task_id, deadline)` — `deadline` должен быть стабилен для одного события;
- `priority` в SDK на данный момент не учитывается — на heads-up влияет важность канала.

## Почему именно `message.android.notification.channel_id`

RuStore SDK выбирает канал в таком порядке:
1. `channelId` из входящего push (`message.android.notification.channel_id`);
2. `ru.rustore.sdk.pushclient.default_notification_channel_id` из `AndroidManifest.xml` клиента;
3. канал по умолчанию, который SDK создаёт сам с `IMPORTANCE_DEFAULT` (только шторка, без heads-up/звука/вибрации).

MobileGateway при согласии пользователя создаёт канал `mg_notifications` с `IMPORTANCE_HIGH`, меткой на значке, `VISIBILITY_PUBLIC`, звуком, вибрацией и световой индикацией (подробности — `docs/notification-permission-policy.md`), а также задаёт manifest meta-data на этот канал как страховку. Но явный `channel_id` в payload всё равно обязателен: он имеет наивысший приоритет и снимает зависимость от настроек манифеста.

`notification.channel_id` (в базовой секции `message.notification`) не является поддерживаемым полем RuStore API — отправка с ним успешна (200), но поле отбрасывается.

## Ожидаемое поведение на устройстве

- Приложение в фоне / открыто другое приложение: heads-up-баннер на ~5 секунд + звук и вибрация (канал создан со всеми включёнными флагами и не включён системный режим «Не беспокоить»).
- Уведомление остаётся в шторке до нажатия или смахивания; метка на значке приложения и показ на экране блокировки задаются каналом по умолчанию и системной настройкой.
- Нажатие открывает MobileGateway и карточку уведомлений.
- При открытом приложении heads-up подавляется системой Android; встроенное всплывающее окно в приложении не используется, индикатор непрочитанных становится жёлтым.
- Сообщение сохраняется в истории карточки уведомлений.

## Чек-лист проверки после деплоя

1. Отправить свежий reminder с `title`+`body` в `message.android.notification`, `channel_id = "mg_notifications"` и `ttl = "3600s"` при свёрнутом приложении: баннер + звук/вибрация, запись в шторке.
2. Включить «Не беспокоить» и повторить: уведомление есть, звука/вибрации нет.
3. Нажать на уведомление: приложение открывается с карточкой уведомлений.
4. При открытом приложении отправить push: появляется жёлтый индикатор непрочитанных уведомлений в карточке.
5. В логах проверить `notification_channel_diagnostics`: `enabled=True`, `mg=4`, `sdk=4`, `mg_badge=True`, `mg_lights=True`, `mg_sound=content://settings/system/notification_sound`, `mg_vibration=True`, `mg_lockscreen=-1000 (PUBLIC)`, `dnd=1`, `asked=True`, `metaChannel=mg_notifications`.

## Ограничения, которые не решаются сервером или клиентом

- **Экран блокировки:** показ уведомлений на экране блокировки определяется системной настройкой телефона. На тестовом устройстве Android принудительно возвращает `lockscreenVisibility=-1000` (`VISIBILITY_SECRET`) для обоих каналов, несмотря на `VISIBILITY_PUBLIC` в коде. Если пользователь скрыл уведомления на экране блокировки, баннер при выключенном экране не появится.
- **Важность канала:** пользователь может вручную понизить важность `mg_notifications` в настройках Android; после этого heads-up исчезнет по решению системы.
- **Дистрибьютор и подпись:** на устройстве должен быть установлен дистрибьютор (RuStore или резервный VK) с разрешением на фоновую работу, а отпечаток подписи APK должен совпадать с проектом в RuStore Console для текущего `project_id`. Подписка на топик должна быть сделана для **текущего** push-токена (после переустановки приложения токен меняется, канал нужно подключить заново по QR/ссылке с новым `device_id`).
