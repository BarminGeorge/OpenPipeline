# Google Antigravity

Antigravity читает кастомизации из `.agents/` (с точкой), а также `AGENTS.md` и
`GEMINI.md`. Папку `OpenPipeline/` без точки и вложенные `OpenPipeline/<role>/skills/` он не
видит, поэтому установщик создаёт стандартный слой:

```text
AGENTS.md                  # тонкая карта, не 10 КБ правил
GEMINI.md                  # ссылка на AGENTS.md
.agents/
  skills/<name>/SKILL.md   # описания и пути к исходным скиллам
  skills.json              # манифест (standard scan + явная регистрация)
  rules/<name>.md          # правила с frontmatter trigger: model_decision
  rules.json
  hooks.json               # PreToolUse: protected paths + push в main
  hooks/protect-paths.sh
```

`bash install.sh --target ../my-project --antigravity` добавляет этот адаптер;
по умолчанию установщик создаёт OpenCode-конфиг, а Antigravity включается явно
(или `--all-harnesses`).

## Progressive disclosure

Каждый файл `.agents/rules/*.md` начинается с frontmatter:

```yaml
---
trigger: model_decision
description: "OpenPipeline: события и метки"
---
```

Antigravity инжектит только путь и описание, а полный текст читает по
необходимости. Стартовый промпт не должен требовать читать все правила сразу:
начни с `OpenPipeline/pipeline brief <N>`.

## Hooks

`.agents/hooks.json` блокирует до записи:

- `write_file`/`edit_file` в `OpenPipeline/pipeline`, `OpenPipeline/lib.sh`, `install.sh`,
  `pipeline.config.json`, `.github/workflows/**`;
- `run_command` с `git push ... main` и командами, меняющими эти файлы.

Хук отвечает JSON `{"decision":"deny"}` и не требует LLM-сессии.

## Детерминированные шаги

Не отправляй `merge` и `epic-watch` в LLM: в Antigravity это делается
`run_workflow`/schedule с командой:

```bash
OpenPipeline/pipeline merge --issue <N>
OpenPipeline/pipeline epic-watch --issue <N>
```

LLM-роль запускай только для творческих переходов (`author`, `reviewer`,
`fixer`, `finalizer`, `planner`, `escalator`). Изолированные workspace
(`share`/`branch`) не дают ролям мешать друг другу; `schedule` заменяет
внешний cron для `sweep`.
