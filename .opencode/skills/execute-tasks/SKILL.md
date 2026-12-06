---
name: execute-tasks
description: Use when an epic is ready and its child tasks need execution — routes to the dispatcher role, which drives the epic's children through author, reviewer and fixer to human acceptance. Triggers on «запускай эпик», «выполняй эпик», «доведи эпик».
---

# Execute tasks

Загрузи роль `agents/roles/dispatcher.md` и `docs/rules/agent-pipeline.md`.

Вход — номер эпика (`kind:epic`), а не общий список задач. Дети эпика — `make task-children N=<эпик>`.

Для запуска ролей запускай сценарий в агенте `.opencode/agent/dispatcher.md`.

Перед batch: `make task-deps`, `make task-status` и таблица эпика в `$env:TEMP\<temp_slug>\dispatch\<эпик>.md` (этап и агент по каждому ребёнку, пересечения Scope, раунды ревью). Веди детей эпика: author → reviewer → fixer, обновляя таблицу после каждого перехода. Переходы делает только dispatcher. В конце передай эпик человеку через `make task-human N=<эпик>`: человек получает assignee. Не пиши код и не ревьюй сам.
