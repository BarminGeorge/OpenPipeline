# OpenCode

```powershell
$env:PIPELINE_LAUNCH_MODE = "command"
$env:PIPELINE_LAUNCH_COMMAND = 'opencode run "Прочитай job-файл {job} и выполни agents/{role}/role.md"'
```

Ядро OpenPipeline не зависит от OpenCode: роли и скиллы — обычный Markdown, job-промпт передаёт пути. OpenCode читает `AGENTS.md` и умеет находить `SKILL.md` в `agents/`.

Если хочешь зарегистрировать роли и скиллы в OpenCode, добавь локальный `opencode.jsonc`. Пример:

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "skills": ["./agents"],
  "agents": {
    "planner": {
      "mode": "primary",
      "system": "{file:agents/planner/role.md}"
    },
    "author": {
      "mode": "all",
      "system": "{file:agents/author/role.md}"
    },
    "reviewer": {
      "mode": "all",
      "system": "{file:agents/reviewer/role.md}"
    },
    "fixer": {
      "mode": "all",
      "system": "{file:agents/fixer/role.md}"
    }
  }
}
```

Этот файл — адаптер, а не часть ядра. Его можно не создавать.
