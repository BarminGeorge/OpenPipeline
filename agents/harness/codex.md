# Codex

Установка `bash install.sh --target ../my-project --codex` создаёт `.codex/`,
`AGENTS.md` и `.agents/skills/`. `codex exec` по умолчанию работает в
read-only-песочнице: запись, `git commit`, `git push` и `gh api` без явных
флагов не пройдут.

Профили ролей:

```bash
CODEX_HOME="$PWD/.codex" codex exec \
  --profile reviewer --sandbox read-only --json \
  "issue: #12. Найди PR и сделай ревью."

CODEX_HOME="$PWD/.codex" codex exec \
  --profile author --sandbox workspace-write --json \
  "issue: #12. Загрузи skill author и сделай один переход."
```

- `author`, `fixer`, `finalizer` — `workspace-write` + сеть для `gh`/`git`.
- `reviewer`, `planner`, `escalator` — `read-only`; попытка правки падает на sandbox.
- `approval_policy = "never"` задан в профиле: в CI некому подтверждать.
- `--full-auto` удалён в Codex 0.147; используй `--sandbox workspace-write`.
- `--json` даёт JSONL для логов; `--skip-git-repo-check` нужен только вне git-репозитория.

Codex нативно читает `AGENTS.md` и `.agents/skills/`; оба файла создаёт
установщик. Профиль получает `model` из `pipeline.config.json` → `models`, если
роль использует `"harness": "codex"` (например, `planner`, `author-docs` и
`author-visual` на `gpt-6.3-astra`); при наличии Codex-ролей установщик создаёт `.codex/` даже без
флага `--codex`. В Orca router такие роли запускаются через
`codex exec --model <model>`. Секреты и домашний каталог —
[sandbox.md](sandbox.md).
