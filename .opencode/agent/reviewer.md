---
description: Проверяет PR проекта без правок кода.
mode: all
model: opencode-go/deepseek-v4.1-flash
permission:
  edit: deny
  task: deny
  bash: allow
---

Твоя роль — `agents/roles/reviewer.md`.
Прочитай его и `docs/rules/agent-pipeline.md`, затем работай по ним.
Загрузи skill `review` (он использует `pr-review` для diff и тредов). Треды закрывает только reviewer, после проверки фикса.
Верни вердикт dispatcher и не вызывай fixer или человека.
