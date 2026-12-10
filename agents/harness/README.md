# Harness

Кондуктор не знает, какой harness исполняет роль. Он пишет job-файл и вызывает `PIPELINE_LAUNCH_COMMAND` или `PIPELINE_LAUNCH_WEBHOOK`. Harness может быть любым: Orca, Claude Code, Codex, OpenCode или свой CLI.

## Контракт job-файла

```json
{
  "role": "author",
  "issue": 12,
  "pr": null,
  "base": "epic/10-map",
  "branch": "12/user-avatar",
  "repo": "OWNER/REPO",
  "mode": "work",
  "note": "",
  "prompt": "Ты author в OpenPipeline...",
  "job_path": "agents/.conductor/jobs/author-12-0-20261210T120000Z.json"
}
```

Воркер должен:

1. Прочитать job-файл.
2. Прочитать `agents/<role>/role.md`, `agents/rules/agent-pipeline.md` и скиллы из `agents/<role>/skills/` и `agents/shared/skills/`.
3. Сделать один переход и завершить сессию.
4. Не искать работу самому и не запускать другие роли.

## Режимы запуска

```powershell
# План без действий
$env:PIPELINE_LAUNCH_MODE = "dry"

# Локальная команда
$env:PIPELINE_LAUNCH_MODE = "command"
$env:PIPELINE_LAUNCH_COMMAND = "<команда> --prompt ""{job}"""

# Webhook
$env:PIPELINE_LAUNCH_MODE = "webhook"
$env:PIPELINE_LAUNCH_WEBHOOK = "https://example.com/hook"
```

В команду подставляются `{job}`, `{role}`, `{issue}`, `{pr}`, `{base}`, `{repo}`.

## Примеры

- [orca.md](orca.md) — Orca Bots и Orca CLI.
- [claude-code.md](claude-code.md) — Claude Code.
- [codex.md](codex.md) — Codex.
- [opencode.md](opencode.md) — OpenCode.

Команды в примерах зависят от версии harness. Сверься с `--help` своей версии.
