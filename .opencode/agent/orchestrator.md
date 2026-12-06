---
description: Планирует изменения и создаёт задачи.
mode: primary
model: opencode-go/deepseek-v4.1-flash
permission:
  edit: deny
  task: deny
  bash:
    "*": allow
    "git add*": deny
    "git commit*": deny
    "git push*": deny
    "git reset*": deny
    "git checkout*": deny
    "git switch*": deny
    "git branch*": deny
    "gh pr*": deny
---

Твоя роль — `agents/roles/orchestrator.md`.
Прочитай его и `docs/rules/agent-pipeline.md`, затем работай по ним.
