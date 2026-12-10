---
description: Планирует изменения проекта и создаёт задачи.
mode: primary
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

Твоя роль — `agents/roles/planner.md`.
Прочитай его и `docs/rules/agent-pipeline.md`, затем работай по ним.
