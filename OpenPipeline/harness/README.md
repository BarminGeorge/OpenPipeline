# Harness

OpenPipeline не знает, какой harness исполняет роль. Роль запускается событием GitHub: метка `state:*` на issue или PR. Harness может быть любым: Orca Bots, Claude Code, Antigravity, Codex, OpenCode или свой watcher.

`install.sh` создаёт кросс-харнес слой `.agents/skills/`, тонкие `AGENTS.md`/`GEMINI.md` и адаптеры. По умолчанию генерируется `opencode.jsonc`; `--claude`, `--codex`, `--antigravity` добавляют свои каталоги, `--all-harnesses` включает всё.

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
Первый шаг: OpenPipeline/pipeline brief 12 --role <role>.
Он даёт контракт, следующий шаг и короткий список файлов. Полные правила читай по ссылкам из брифа, не все сразу.
Сделай работу, поставь следующий state:* командой OpenPipeline/pipeline stage и заверши сессию.
Не можешь завершить переход — OpenPipeline/pipeline fail <N> --note "<причина>" и заверши. Не оставляй claim.
```

Если harness умеет роль-агента (`opencode run --agent <role>`), `role.md` уже в system prompt: первым сообщением достаточно `issue: #12. Запусти OpenPipeline/pipeline brief 12 --role <role>, загрузи skill <id> и выполни переход.` Модель и harness роли в OpenCode и Orca настраиваются через `pipeline.config.json` → `models` — [opencode.md](opencode.md#модели-по-ролям).

## Триггеры

| метка | роль |
|---|---|
| `state:ready` | `author` |
| `state:review` | `reviewer` |
| `state:fix` | `fixer` |
| `state:approved` | `OpenPipeline/pipeline merge --issue <N>` |
| `state:epic-final` | `finalizer` |
| `state:rework` | `planner` |
| `state:escalated` | `escalator` |
| issue closed | `OpenPipeline/pipeline epic-watch --issue <N>` |

## Лимиты

Глобальные лимиты задаются в настройках триггеров: `max_writers`, `max_reviewers`, `max_epics`. Если платформа не умеет глобальный лимит, используй `concurrency` на уровне workflow или слот-метки; в Orca `sweep --max-writers` берёт `max_writers` из `pipeline.config.json`, а `--max-launch` ограничивает пачку запусков. Параллельные авторы работают в отдельных worktree — см. [sandbox.md](sandbox.md#worktree).

## GitHub token

Метки, поставленные через `GITHUB_TOKEN`, не запускают новые workflow. Для цепочки «метка → следующий бот» нужен PAT/GitHub App или бот, который ходит под аккаунтом человека.

## Примеры

- [orca.md](orca.md) — Orca Bots и Orca CLI.
- [claude-code.md](claude-code.md) — Claude Code: `.claude/agents`, скиллы, PreToolUse.
- [antigravity.md](antigravity.md) — Google Antigravity: `.agents/`, rules, hooks, run_workflow.
- [codex.md](codex.md) — Codex: профили sandbox и `.agents/skills`.
- [opencode.md](opencode.md) — OpenCode: `opencode.jsonc` и per-agent permissions.
- [github-actions.md](github-actions.md) — Actions как триггер.
- [sandbox.md](sandbox.md) — контейнер и worktree без домашней папки, `.env` и ключей.

Команды зависят от версии harness. Сверься с `--help` своей версии.
