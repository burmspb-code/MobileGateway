---
description: Переключить слабую модель между GLM-4.7-Flash и Nemotron 3.5 Lightning
---

Переключи **только слабую модель** OpenCode. У команды нет `model:` во frontmatter: она работает на модели сессии и доступна, даже если слабая модель не отвечает.

Варианты:
- основная слабая: `zai/glm-4.7-flash`
- резервная слабая: `neuralgate/nvidia/nemotron-3.5-lightning:free` (провайдер NeuralGate)

Порядок:

1. Прочитай `agents.interviewer.model`, `agents.finisher.model`, `agents.session_compactor.model` и `agents.compaction.model` в `opencode.json` проекта и в `C:\My_projects\_agent-kit\opencode.json`.
2. Если активна `zai/glm-4.7-flash` — замени все четыре поля на `neuralgate/nvidia/nemotron-3.5-lightning:free`; если активна резервная — верни `zai/glm-4.7-flash`. Поля `model`, `agents.build.model`, `compaction.buffer` не трогай.
3. В `.opencode/commands/o/*.md` проекта и kit замени `model:` во frontmatter с одного ID на другой — иначе `/o/update` откатит команды. Файлы `model-strong.md` и `model-weak.md` не меняй: они должны остаться без `model:`.
4. В документах проекта (`AGENTS.md`, `README.md`, `docs/workflow.md`, `КОМАНДЫ.md`) и их копиях в kit замени только ID слабой модели на активный теперь. Строки про резерв и ID основной модели оставь как есть.
5. Перед переключением на резерв проверь, что на сервере OpenCode задана переменная окружения `NEURALGATE_API_KEY`: ключ в `opencode.json` не хранится, без переменной провайдер не активен.
6. Покажи, какая слабая модель активна, и список изменённых файлов. Коммит — по обычному правилу (`/o/finish`).
