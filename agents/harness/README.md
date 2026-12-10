# Harness

OpenPipeline не знает, какой harness исполняет роль. Роль запускается событием GitHub: метка `state:*` на issue или PR. Harness может быть любым: Orca Bots, Claude Code, Codex, OpenCode или свой watcher.

## Контракт запуска

Событие даёт боту:

- номер issue или PR;
- текущую метку (`state:ready`, `state:review`, ...);
- роль, которую нужно выполнить.

Промпт бота:

```text
Ты <role> в OpenPipeline. Один переход.
issue: #12
pr: #34
Прочитай agents/<role>/role.md и agents/rules/agent-pipeline.md.
role.md назовёт нужные правила и skill; загружай их по одному, не все сразу.
Сделай работу, поставь следующий state:* командой agents/pipeline stage и заверши сессию.
Не можешь завершить переход — agents/pipeline fail <N> --note "<причина>" и заверши. Не оставляй claim.
```

Если harness умеет роль-агента (`opencode run --agent <role>`), `role.md` уже в system prompt: первым сообщением достаточно `issue: #12. Загрузи skill <id> и выполни переход.` Остальное — в скилле.

## Триггеры

| метка | роль |
|---|---|
| `state:ready` | `author` |
| `state:review` | `reviewer` |
| `state:fix` | `fixer` |
| `state:approved` | `agents/pipeline merge --issue <N>` |
| `state:epic-final` | `finalizer` |
| `state:rework` | `planner` |
| `state:escalated` | `escalator` |
| issue closed | `agents/pipeline epic-watch --issue <N>` |

## Лимиты

Глобальные лимиты задаются в настройках триггеров: `max_writers`, `max_reviewers`, `max_epics`. Если платформа не умеет глобальный лимит, используй `concurrency` на уровне workflow или слот-метки.

## GitHub token

Метки, поставленные через `GITHUB_TOKEN`, не запускают новые workflow. Для цепочки «метка → следующий бот» нужен PAT/GitHub App или бот, который ходит под аккаунтом человека.

## Примеры

- [orca.md](orca.md) — Orca Bots и Orca CLI.
- [claude-code.md](claude-code.md) — Claude Code.
- [codex.md](codex.md) — Codex.
- [opencode.md](opencode.md) — OpenCode.
- [github-actions.md](github-actions.md) — Actions как триггер.

Команды зависят от версии harness. Сверься с `--help` своей версии.
