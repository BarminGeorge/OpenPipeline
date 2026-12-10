# Codex

```powershell
$env:PIPELINE_LAUNCH_MODE = "command"
$env:PIPELINE_LAUNCH_COMMAND = 'codex exec "Прочитай job-файл {job} и выполни agents/{role}/role.md"'
```

Codex читает `AGENTS.md`. Роль, правила и скиллы перечислены в job-промпте, поэтому дополнительная конфигурация не нужна.

Для изоляции работы запускай Codex в отдельном worktree — вручную или через Orca.
