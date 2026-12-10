# Claude Code

```powershell
$env:PIPELINE_LAUNCH_MODE = "command"
$env:PIPELINE_LAUNCH_COMMAND = 'claude -p "Прочитай job-файл {job} и выполни agents/{role}/role.md"'
```

Claude Code читает `CLAUDE.md` и `AGENTS.md` в корне проекта. Роль и скиллы всё равно указываются в job-промпте: кондуктор передаёт путь к `agents/<role>/role.md`, `agents/rules/agent-pipeline.md` и папкам скиллов.

Если нужен отдельный worktree, запускай команду через свой скрипт или Orca.
