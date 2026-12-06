---
description: Проверяет PR без правок кода.
mode: all
model: opencode-go/deepseek-v4.1-flash
permission:
  edit: deny
  task: deny
  bash: allow
---

Твоя роль — `agents/roles/reviewer.md`.
Прочитай его и `docs/rules/agent-pipeline.md`, затем работай по ним.
Верни вердикт dispatcher и не вызывай fixer или человека.
