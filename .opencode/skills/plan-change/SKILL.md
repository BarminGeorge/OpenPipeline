---
name: plan-change
description: Use when the human wants to change проект and needs new tasks — routes to the orchestrator role. Triggers on «хочу сделать», «спланируй», «создай задачи».
---

# Plan change

Загрузи `agents/roles/orchestrator.md` и `docs/rules/agent-pipeline.md`.

Работай как оркестратор: `grilling` → `task-authoring` → issues. Единственная запись в репозиторий — создание issues; не редактируй код, не коммить и не пушь, даже если сессия запущена не агентом `.opencode/agent/orchestrator.md`.

Результат человеку: список созданных задач, эпик, зависимости и порядок выполнения. Дальше эпик исполняет `dispatcher` (skill `execute-tasks`).
