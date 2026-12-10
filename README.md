# Agent pipeline template

Переносимый пайплайн для проектов с агентами: роли, диспетчер эпиков, GitHub Issues как контракт, claim-протокол, PR guard, визуальная приёмка и Python-инструменты. Без привязки к конкретному стеку.

## Что внутри

- `agents/roles/` — `planner`, `dispatcher`, `author`, `reviewer`, `fixer`.
- `.opencode/agent/` — обёртки ролей для OpenCode (`mode: all`/`primary`).
- `.opencode/skills/` — `plan-change`, `roadmap`, `grilling`, `task-authoring`, `execute-tasks`, `dispatch`, `author`, `review`, `fix`, `pr-review`, `pr-fix`, `visual-proof`.
- `docs/rules/` — пайплайн, git, GitHub-настройки и стиль текста.
- `agents/task.py` — очередь, claim/TTL, review/done, `children` эпика, таблица эпика, Project sync, assignee-человек.
- `agents/pr_guard.py` — проверка `Closes #N`, Scope, защищённых путей, ассетов и секретов.
- `agents/check_docs.py` — проверка относительных ссылок в Markdown.
- `tools/proof.py` — самодостаточный markdown-пруф из issue и diff.
- `tools/labels.py` — метки из `.github/labels.json` (`--check` / `--apply`).
- `tools/roadmap.py` — блок статуса эпиков в `docs/roadmap.md`.
- `.github/` — формы задачи/эпика/бага, PR-шаблон, `labels.json`, `project.json.example`, workflows: CI, PR guard, claims, human-resume, notify-human, delete-branch.
- `pipeline.config.json` — единственное место с настройками проекта.

## Установка

```powershell
git clone https://github.com/BarminGeorge/agent-pipeline-template.git
cd agent-pipeline-template
python install.py --target ..\my-project
```

Установщик спрашивает имя проекта, GitHub-логин человека, ветку и временную папку, копирует файлы, не перезаписывая существующие без `--force`, подставляет `{{PROJECT}}`, `{{HUMAN}}`, `{{DEFAULT_BRANCH}}`, `{{TEMP_SLUG}}` и создаёт `pipeline.config.json`.

Ручной вариант: скопируй `AGENTS.md`, `Makefile`, `opencode.jsonc`, `agents/`, `docs/rules/`, `.opencode/`, `.github/`, `tools/`, `.githooks/` в проект и заполни `pipeline.config.json`.

После установки:

1. `make setup` — включить git-хук против прямого push в default branch.
2. Заполнить раздел «Проект» в `AGENTS.md`.
3. Дополнить `Makefile` целью `check` своими fmt/lint/test.
4. Поправить `OWNER/REPO` в `.github/ISSUE_TEMPLATE/config.yml`.
5. `make labels-sync` — создать метки из `.github/labels.json`.
6. Для GitHub Project — создать поля `Status`, `Priority`, `Size`, `Area`, `Agent`, `Branch`, скопировать `.github/project.json.example` в `.github/project.json` и заполнить id. Project — зеркало, очередь — метки.
7. Проверить: `make check`, `make roadmap`.

## `pipeline.config.json`

```json
{
  "project": "My project",
  "default_branch": "main",
  "human": "my-github-login",
  "temp_slug": "agent-pipeline",
  "areas": ["docs", "infra", "ui", "api", "data"],
  "protected_paths": ["agents/config.py", "agents/common.py", "agents/task.py", "agents/pr_guard.py", "agents/check_docs.py", "tools/proof.py", "tools/labels.py", "Makefile", "pipeline.config.json"],
  "protected_prefixes": [".github/workflows/"],
  "build_artifacts": ["target/", "dist/", "build/", "node_modules/", "out/"],
  "visual_proof_required_for": ["src/", "app/", "lib/", "assets/", "public/"],
  "reviewed_assets": []
}
```

- `human` — GitHub-логин, которому назначается задача/PR при handoff.
- `visual_proof_required_for` — пути, где `Visual proof: none` запрещён (код и ассеты).
- `reviewed_assets` — префиксы путей, куда генератор проекта может добавлять новые бинарные файлы (например, `assets/generated/`); остальные новые ассеты PR guard блокирует.
- `build_artifacts` — префиксы артефактов сборки, которые PR guard не пускает в diff.
- `protected_paths` — файлы пайплайна; их правка требует `scope:override`.

## Метки

Метки заводятся из `.github/labels.json` (`make labels-sync`), руками не создаются:

- `state:triage`, `state:ready`, `state:review`
- `claim:dispatcher`, `claim:author`, `claim:reviewer`, `claim:fixer`
- `kind:epic`, `needs-human`, `scope:override`

`Area`, `Size` и `Priority` — dropdown в форме issue и поля Project, не метки. TTL claim: dispatcher 24 ч, остальные 12 ч; протухшие снимает `claims.yml`.

## Запуск

- Планирование: `plan-change` → `planner` → (при первом запуске `roadmap`) → эпик + задачи.
- Исполнение: `execute-tasks` → `dispatcher` на номер эпика; он ведёт таблицу детей и запускает `author`, `reviewer`, `fixer`.
- Отклонённый финальный PR эпика: `/rework <эпик>` — переделка в том же PR.
- Человек получает задачу через assignee: `make task-human N=<N>`; PR — `make pr-human N=<N>`.
- Проверки: `make check`. Пруф: `make proof N=<N>`. Карта: `make roadmap`.

## Модель

`opencode.jsonc` задаёт `opencode-go/deepseek-v4.1-flash` для проекта и субагентов. Без `#variant` включается дефолтный режим размышлений. Поменяй модель под свой провайдер.

## Лицензия

MIT — добавь `LICENSE`, если публикуешь.
