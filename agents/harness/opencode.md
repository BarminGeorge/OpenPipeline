# OpenCode

Запускай OpenCode из GitHub Actions, локального watcher или вручную по метке.

```powershell
opencode run "Ты author в OpenPipeline. issue: #12. Прочитай agents/author/role.md, agents/rules/agent-pipeline.md и agents/rules/events.md. Сделай переход, поставь следующий state:* и заверши сессию."
```

OpenCode читает `AGENTS.md` и умеет находить `SKILL.md` в `agents/`.

Если хочешь зарегистрировать роли и скиллы в OpenCode, добавь локальный `opencode.jsonc`. Пример:

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "skills": ["./agents"],
  "agents": {
    "planner": { "mode": "primary", "system": "{file:agents/planner/role.md}" },
    "author": { "mode": "all", "system": "{file:agents/author/role.md}" },
    "reviewer": { "mode": "all", "system": "{file:agents/reviewer/role.md}" },
    "fixer": { "mode": "all", "system": "{file:agents/fixer/role.md}" },
    "finalizer": { "mode": "all", "system": "{file:agents/finalizer/role.md}" },
    "escalator": { "mode": "all", "system": "{file:agents/escalator/role.md}" }
  }
}
```

Этот файл — адаптер, а не часть ядра.
