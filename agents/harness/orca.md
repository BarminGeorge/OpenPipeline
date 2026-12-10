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

```bash
agents/pipeline merge --pr <PR>
agents/pipeline epic-watch --issue <N>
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

## Sweep после простоя

Webhook не переигрывает старые события. Пока Orca выключена, задачи в `state:*` ждут без запуска. Периодический `agents/pipeline sweep` догоняет текущее состояние:

```bash
orca automations create \
  --bot pipeline \
  --name "pipeline: sweep" \
  --trigger "*/5 * * * *" \
  --precheck "bash agents/pipeline sweep --check" \
  --precheck-timeout 120 \
  --prompt "bash agents/pipeline sweep --apply" \
  --runs-in new \
  --results-to none
```

`--check` возвращает 0 только когда есть задачи без claim. `--apply` переставляет `state:*` и запускает нужную роль через webhook. `--min-age` (5 минут) не даёт расписанию зациклиться на одной задаче.

Это schedule-автоматизация, а не webhook: она работает, даже если приложение было закрыто. Пропущенные запуски Orca выполняет по `missedRunPolicy`.

## CLI

Если запускаешь вручную:

```bash
orca run --prompt "Ты author в OpenPipeline. issue: #12. Прочитай agents/author/role.md и сделай переход."
```
