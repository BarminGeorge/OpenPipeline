# Orca

Orca Bots умеют запускать автоматизацию по GitHub-событию, включая метки. Это удобный вариант: один бот на роль, триггер — `state:*`.

## Триггеры

В настройках автоматизации бота выбери GitHub-событие «метка»:

- author: `state:ready`
- reviewer: `state:review`
- fixer: `state:fix`
- finalizer: `state:epic-final`
- planner: `state:rework`
- escalator: `state:escalated`

Для merge и epic-watch проще не LLM-бот, а команда:

```powershell
python agents/merge.py --pr <PR>
python agents/epic_watch.py --issue <N>
```

## Промпт бота

```text
Ты воркер OpenPipeline. Получил событие по issue #<N>.
Прочитай agents/<role>/role.md, agents/rules/agent-pipeline.md,
agents/rules/events.md и скиллы роли.
Сделай один переход, поставь следующий state:* и заверши сессию.
Не ищи работу сам и не запускай другие роли.
```

`SOUL.md` бота может быть коротким: роль, проект, где читать правила. `MEMORY.md` Orca ведёт сам.

## CLI

Если запускаешь вручную:

```powershell
orca run --prompt "Ты author в OpenPipeline. issue: #12. Прочитай agents/author/role.md и сделай переход."
```
