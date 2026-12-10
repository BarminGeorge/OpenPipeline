---
name: plan-change
description: Use when the human wants to change the project and needs new tasks — routes to the planner role. Triggers on «хочу сделать», «спланируй», «создай задачи».
---

# Plan change

Загрузи роль `agents/roles/planner.md` и `agents/rules/agent-pipeline.md`.

Работай как планировщик: `roadmap` → `grilling` → `task-authoring` → issues. Единственная запись в репозиторий — создание issues; не редактируй код, не коммить и не пушь.

Если `agents/roadmap.md` нет — сначала skill `roadmap`: карта проекта, потом задачи. Новый эпик сначала попадает в карту, потом в issue.

Результат человеку: список задач, эпик, зависимости и порядок; дальше эпик исполняет `dispatcher` (skill `execute-tasks`).
