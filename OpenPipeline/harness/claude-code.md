# Claude Code

Установка `bash install.sh --target ../my-project --claude` создаёт:

- `.claude/agents/<role>.md` — по одному агенту на роль; у `reviewer`, `planner` и `escalator` в `tools` нет `Edit`/`Write`;
- `.claude/skills/` — те же ссылки на исходные скиллы, что в `.agents/skills/`;
- `.claude/settings.json` и `.claude/hooks/protect-paths.sh` — PreToolUse-хук и запрет правок `OpenPipeline/pipeline`, `OpenPipeline/lib.sh`, `install.sh`, `pipeline.config.json`;
- `.agents/` и `AGENTS.md` — общая кросс-харнес карта.

Headless-запуск роли (CI, watcher):

```bash
# пишущая роль
claude -p --agent author \
  --permission-mode acceptEdits \
  --allowedTools "Bash,Read,Grep,Glob,Edit,Write" \
  --max-turns 80 --output-format json \
  "issue: #12. Загрузи свой skill и сделай один переход."

# читающая роль: без Edit/Write и без acceptEdits
claude -p --agent reviewer \
  --permission-mode plan \
  --allowedTools "Bash,Read,Grep,Glob" \
  --max-turns 60 --output-format json \
  "issue: #12. Найди PR через OpenPipeline/pipeline brief и сделай ревью."
```

Почему так:

- без `--permission-mode`/`--allowedTools` headless-запуск не сможет выполнить `Bash`, `Edit` и `Write`;
- `--max-turns` не даёт зациклиться и исчерпать лимиты;
- `--output-format json` даёт машинно-читаемый результат для watcher;
- `reviewer`, `planner`, `escalator` физически не получают инструменты записи.

`claude -p` не сохраняет интерактивные подтверждения: в CI передавай токены через
`GH_TOKEN`, а не через файлы домашней папки. Песочница и запрет секретов —
[OpenPipeline/harness/sandbox.md](sandbox.md).
