# Codex

Запускай Codex из GitHub Actions, локального watcher или вручную по метке.

```powershell
codex exec "Ты author в OpenPipeline. issue: #12. Прочитай agents/author/role.md, agents/rules/agent-pipeline.md и agents/rules/events.md. Сделай переход, поставь следующий state:* и заверши сессию."
```

Codex читает инструкции проекта, если они есть (`AGENTS.md` или аналог). Роль, правила и скиллы перечислены в промпте, дополнительная конфигурация не нужна.

Для триггера по метке подойдёт workflow или watcher, который вызывает эту команду с номером issue/PR из события.
