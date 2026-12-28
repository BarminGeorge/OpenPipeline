# Codex

Профили ролей хранятся в `OpenPipeline/harness/runtime/codex/`.
`codex exec` по умолчанию работает в
read-only-песочнице: запись, `git commit`, `git push` и `gh api` без явных
флагов не пройдут.

Профили ролей:

```bash
codex exec --sandbox read-only --json \
  "issue: #12. Выполни OpenPipeline/pipeline brief 12 --role reviewer и сделай ревью."

codex exec --sandbox workspace-write --json \
  "issue: #12. Выполни OpenPipeline/pipeline brief 12 --role author и сделай один переход."
```

- `author`, `fixer`, `finalizer` — `workspace-write` + сеть для `gh`/`git`.
- `reviewer`, `planner`, `escalator` — `read-only`; попытка правки падает на sandbox.
- `approval_policy = "never"` задан в профиле: в CI некому подтверждать.
- `--full-auto` удалён в Codex 0.147; используй `--sandbox workspace-write`.
- `--json` даёт JSONL для логов; `--skip-git-repo-check` нужен только вне git-репозитория.

Бриф указывает пути к исходным инструкциям и скиллам роли. Профиль получает
`model` из `OpenPipeline/pipeline.config.json` → `models`, если
роль использует `"harness": "codex"` (например, `planner`, `author-docs` и
`author-visual` на `gpt-6.3-astra`). В Orca router такие роли запускаются через
`codex exec --model <model>`. Секреты и домашний каталог —
[sandbox.md](sandbox.md).
