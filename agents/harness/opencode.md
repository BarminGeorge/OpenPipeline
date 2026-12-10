# OpenCode

Запускай OpenCode из GitHub Actions, локального watcher или вручную по метке.

С адаптером ниже роль задаётся агентом, а первым сообщением грузится скилл:

```powershell
opencode run --agent author "issue: #12. Загрузи skill author и выполни переход."
```

Без адаптера роль и правила читаются как файлы, а `role.md` называет нужный skill:

```powershell
opencode run "Ты author в OpenPipeline. issue: #12. Прочитай agents/author/role.md, agents/rules/agent-pipeline.md и agents/rules/events.md. Загрузи skill, который назовёт role.md. Сделай переход, поставь следующий state:* и заверши сессию."
```

OpenCode читает инструкции проекта, если они есть (`AGENTS.md`, `CLAUDE.md` или аналог). Скиллы из `agents/` по умолчанию не регистрируются: нативный `skill` видит только `.opencode/skills`, `.claude/skills`, `.agents/skills`, глобальные каталоги и явные `skills` из конфига. Без адаптера роль называет skill, а агент читает `SKILL.md` обычным `read` по пути.

Чтобы `skill plan-epic`, `skill roadmap` и остальные работали по ID, добавь локальный `opencode.jsonc`. Пример:

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "skills": [
    "./agents/planner/skills",
    "./agents/author/skills",
    "./agents/reviewer/skills",
    "./agents/fixer/skills",
    "./agents/finalizer/skills",
    "./agents/escalator/skills",
    "./agents/shared/skills"
  ],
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

Не указывай `"./agents"` целиком: OpenCode считает flat-скиллами любые `*.md` в корне source-каталога, поэтому в список попадут `agents/README.md` и `agents/CONTRIBUTING.md`. Перечисляй только каталоги со скиллами.

Этот файл — адаптер, а не часть ядра.
