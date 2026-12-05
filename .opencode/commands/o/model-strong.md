---
description: Переключить основную модель между H4 flash Free и DeepSeek V4.1 Flash Free
---

Переключи **только основную модель** OpenCode. У команды нет `model:` во frontmatter: она работает на модели сессии.

Варианты:
- основной: `opencode/hy4-flash-free`
- резервный: `opencode/deepseek-v4.1-flash-free`

Порядок:

1. Прочитай `model` и `agents.build.model` в `opencode.json` проекта и в `C:\My_projects\_agent-kit\opencode.json`.
2. Если активен `opencode/hy4-flash-free` — замени оба поля на `opencode/deepseek-v4.1-flash-free`; если активен резервный — верни `opencode/hy4-flash-free`. Слабые модели агентов, `compaction.buffer` и остальные поля не трогай.
3. В документах проекта (`AGENTS.md`, `README.md`, `docs/workflow.md`, `docs/INDEX.md`, `КОМАНДЫ.md`) и их копиях в kit замени только ID основной модели на активный теперь. Строки про резерв и ID слабых моделей оставь как есть.
4. Покажи, какая основная модель активна, и список изменённых файлов. Коммит — по обычному правилу (`/o/finish`).
