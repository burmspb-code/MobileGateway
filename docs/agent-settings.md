# Агентские настройки проекта

Дефолт манифеста. При копировании в новый проект файл становится локальной настройкой: отражает текущий режим моделей и правила работы. `/o/update` обновляет агентские файлы из kit, но не перезаписывает этот файл; `/o/reset` восстанавливает его из kit.

## Команды

| Команда | Что делает | Модель |
|---|---|---|
| `/o/start` | Старт — синхронизация наработок, проверки, выбор темы и брифинг | `tokenharbor/deepseek-v4.1-flash:free` |
| `/o/finish` | Завершение темы — карточка, связи, проверки и коммит | `tokenharbor/deepseek-v4.1-flash:free` |
| `/o/topics` | Показать все темы: текущую, активные, ожидающие и архивные | `tokenharbor/deepseek-v4.1-flash:free` |
| `/o/switch` | Сменить текущую тему (аргумент — название или номер) | `tokenharbor/deepseek-v4.1-flash:free` |
| `/o/close` | Закрыть текущую тему — финиш, архив и коммит | `tokenharbor/deepseek-v4.1-flash:free` |
| `/o/archive` | Показать закрытые темы — посмотреть или возобновить | `tokenharbor/deepseek-v4.1-flash:free` |
| `/o/docs` | Прочитать нужный документ проекта по карте документации | `tokenharbor/deepseek-v4.1-flash:free` |
| `/o/help` | Показать список всех доступных команд `/o/*` с описаниями | `tokenharbor/deepseek-v4.1-flash:free` |
| `/o/update` | Обновить агентские файлы проекта из `_agent-kit`, сохранив локальный выбор моделей | `tokenharbor/deepseek-v4.1-flash:free` |
| `/o/model-strong` | Переключить основную модель между Hy4 flash Free и DeepSeek V4.1 Flash Free | `tokenharbor/deepseek-v4.1-flash:free` |
| `/o/model-weak` | Переключить слабую модель между GLM-4.7-Flash и DeepSeek V4.1 Flash Free (Token Harbor, нужен VPN) | `tokenharbor/deepseek-v4.1-flash:free` |
| `/o/one-model` | Одна модель — перевести оркестрацию на сильную модель или вернуть слабую | `tokenharbor/deepseek-v4.1-flash:free` |
| `/o/reset` | Сбросить агентские настройки проекта к дефолтам `_agent-kit` | `tokenharbor/deepseek-v4.1-flash:free` |

Колонка «Модель» — локальное состояние проекта. При `/o/model-*`, `/o/one-model` и `/o/reset` обновляй её. У команд без `model:` во frontmatter указана модель текущей сессии — здесь `opencode/hy4-flash-free`.

## Режим моделей

- Активный режим: обычный — основная `opencode/hy4-flash-free`, слабая `tokenharbor/deepseek-v4.1-flash:free`.
- Основная модель: `opencode/hy4-flash-free`; основная слабая: `zai/glm-4.7-flash` (не меняется); альтернатива: `tokenharbor/deepseek-v4.1-flash:free` (Token Harbor, только с VPN). Провайдер `neuralgate` удалён из конфигурации.
- Сейчас включён обычный режим; слабая модель — `tokenharbor/deepseek-v4.1-flash:free`.

## Правила работы

- Быстрые команды: полный рецепт в файле команды, `docs/workflow.md` не читать, `/o/finish` не вызывать, коммит — только по явной просьбе.
- Медленные команды: сценарий в `docs/workflow.md`, читать только нужный раздел.
- Проверки: `ruff check .` перед коммитом; `.env`, ключи и секреты не коммитить.
- Текущая тема — `docs/handoff.md`, реестр — `docs/topics/INDEX.md`.
- `.gitignore` проекта явно отрицает глобальные исключения из `~\.config\git\ignore`; `/o/start` и `/o/update` проверяют и восстанавливают эти строки, `/o/finish` добавляет разрешённые файлы в индекс перед коммитом.

## Синхронизация

- Универсальные файлы из `_agent-kit`: `AGENTS.md`, `docs/workflow.md`, `docs/topics/_template.md`, `opencode.json`, `.gitignore`, `КОМАНДЫ.md`, `ИНСТРУКЦИЯ.md`, `.opencode/commands/o/*.md`.
- Локальные настройки, которые не перезаписываются: `docs/agent-settings.md`, `docs/handoff.md`, `docs/INDEX.md`, `docs/decisions.md`, `docs/topics/INDEX.md`, карточки тем и выбор моделей.
- `README.md` — документация пользователя: автоматически не копируется, не перезаписывается и не создаётся заново.
- `/o/update` обновляет универсальные файлы без сброса локального состояния; `/o/reset` сбрасывает к дефолтам kit.

## Ссылки

- `docs/workflow.md` — детальные сценарии, по ссылке при необходимости.
- `docs/topics/INDEX.md` — реестр тем.
- `docs/handoff.md` — активная тема и состояние режима (в gitignore).
