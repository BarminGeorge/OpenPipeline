---
name: execute-tasks
description: Use when an epic is ready and its child tasks need execution, or when a rejected epic PR needs rework — routes to the dispatcher role, which drives the epic's children through author, reviewer and fixer to human acceptance. Triggers on «запускай эпик», «выполняй эпик», «доведи эпик», «переделай эпик».
---

# Execute tasks

Загрузи роль `agents/roles/dispatcher.md` и `agents/rules/agent-pipeline.md`.

Вход — номер эпика (`kind:epic`), а не общий список задач. Как вести эпик — skill `dispatch`; роль задаёт очередность.

Если финальный PR эпика отклонён человеком, входи в тот же эпик: `dispatcher` разберёт отзыв, опубликует план и переделает работу в том же PR. Вход — команда `/rework <эпик>`. Закрывать PR и заводить новый эпик не нужно.
