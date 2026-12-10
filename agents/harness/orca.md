# Orca

Orca запускает любой CLI-агент в отдельном worktree и умеет будить бота из командной строки или webhook. Это удобный вариант для кондуктора: одна команда запускает роль в новом worktree.

```powershell
$env:PIPELINE_LAUNCH_MODE = "command"
$env:PIPELINE_LAUNCH_COMMAND = 'orca run --bot {role} --prompt "job: {job}"'
```

Для webhook:

```powershell
$env:PIPELINE_LAUNCH_MODE = "webhook"
$env:PIPELINE_LAUNCH_WEBHOOK = "<URL webhook Orca>"
$env:PIPELINE_LAUNCH_TOKEN = "<bearer, если нужен>"
```

Контракт для Orca-бота: получить `prompt` из webhook или job-файла, прочитать роль и скиллы, сделать переход, завершиться. Бот не ищет работу сам: очередь ведёт кондуктор.

Если Orca Bot живёт в `~/.orca/bots/<name>`, его `SOUL.md` может быть коротким:

```markdown
# OpenPipeline worker

Ты воркер OpenPipeline. Получаешь job-файл от кондуктора.
Прочитай agents/<role>/role.md, agents/rules/agent-pipeline.md и скиллы роли.
Сделай один переход и заверши сессию. Не запускай другие роли.
```

`MEMORY.md` и остальные файлы бота Orca создаёт сам.
