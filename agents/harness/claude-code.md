# Claude Code

Запускай Claude Code из GitHub Actions, локального watcher или вручную по метке.

```powershell
claude -p "Ты author в OpenPipeline. issue: #12. Прочитай agents/author/role.md, agents/rules/agent-pipeline.md и agents/rules/events.md. Сделай переход, поставь следующий state:* и заверши сессию."
```

Claude Code читает `CLAUDE.md` и `AGENTS.md`, если проект их добавит. Роль, правила и скиллы всё равно перечислены в промпте.

Для триггера по метке подойдёт workflow или watcher, который вызывает эту команду с номером issue/PR из события.
