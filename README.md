# Agent pipeline template

Переносимый пайплайн для проектов с агентами: роли, диспетчер эпиков, GitHub Issues как контракт, PR guard, визуальная приёмка и Python-инструменты. Без привязки к конкретному стеку.

## Что внутри

- `agents/roles/` — `orchestrator`, `dispatcher`, `author`, `reviewer`, `fixer`.
- `.opencode/agent/` — обёртки ролей для OpenCode (`mode: all`/`primary`).
- `.opencode/skills/` — `plan-change`, `execute-tasks`, `task-authoring`, `visual-proof`.
- `docs/rules/` — пайплайн и git-правила.
- `agents/task.py` — claim/очередь/review/done, `children` эпика, assignee-человек.
- `agents/pr_guard.py` — проверка `Closes #N`, Scope, защищённых путей, ассетов и секретов.
- `agents/check_docs.py` — проверка относительных ссылок в Markdown.
- `tools/proof.py` — самодостаточный HTML-пруф из issue и diff.
- `.github/` — формы задачи/эпика, PR-шаблон, CI и PR guard workflows.
- `pipeline.config.json` — единственное место с настройками проекта.

## Установка

```powershell
git clone https://github.com/BarminGeorge/agent-pipeline-template.git
cd agent-pipeline-template
python install.py --target ..\my-project
```

Установщик спрашивает имя проекта, GitHub-логин человека, ветку и временную папку, копирует файлы, не перезаписывая существующие без `--force`, и создаёт `pipeline.config.json`.

Ручной вариант: скопируй `AGENTS.md`, `Makefile`, `opencode.jsonc`, `agents/`, `docs/rules/`, `.opencode/`, `.github/`, `tools/`, `.githooks/` в проект и заполни `pipeline.config.json`.

После установки:

1. `make setup` — включить git-хук против прямого push в default branch.
2. Заполнить раздел «Проект» в `AGENTS.md`.
3. Дополнить `Makefile` целью `check` своими fmt/lint/test.
4. Поправить `OWNER/REPO` в `.github/ISSUE_TEMPLATE/config.yml`.
5. Создать метки (см. ниже).
6. Для GitHub Project — создать поля `Status`, `Priority`, `Size`, `Area`, `Agent`, `Branch`; Project остаётся зеркалом, очередь — метки.
7. Проверить: `make check`.

## `pipeline.config.json`

```json
{
  "project": "My project",
  "default_branch": "main",
  "human": "my-github-login",
  "temp_slug": "agent-pipeline",
  "areas": ["docs", "infra", "ui", "api", "data"],
  "protected_paths": ["agents/config.py", "agents/common.py", "agents/task.py", "agents/pr_guard.py", "Makefile"],
  "protected_prefixes": [".github/workflows/"],
  "build_artifacts": ["target/", "dist/", "build/", "node_modules/"],
  "visual_proof_required_for": ["src/", "app/", "lib/", "assets/", "public/"]
}
```

- `human` — GitHub-логин, которому назначается задача/PR при handoff.
- `visual_proof_required_for` — пути, где `Visual proof: none` запрещён (код и ассеты).
- `build_artifacts` — префиксы артефактов сборки, которые PR guard не пускает в diff.
- `protected_paths` — файлы пайплайна; их правка требует `scope:override`.

## Метки

Создай в репозитории:

- `state:triage`, `state:ready`, `state:claimed`, `state:review`, `state:blocked`
- `agent-ok`, `needs-human`, `kind:epic`
- `priority:P0`…`P3`, `size:S`/`M`/`L`
- `area:<name>` под список `areas`
- `scope:override` (только человек с write-доступом)

## Запуск

- Планирование: `plan-change` → `orchestrator` → эпик + задачи.
- Исполнение: `execute-tasks` → `dispatcher` на номер эпика; он ведёт таблицу детей и запускает `author`, `reviewer`, `fixer`.
- Человек получает задачу через assignee: `make task-human N=<N>`; PR — `make pr-human N=<N>`.
- Проверки: `make check`.
- Пруф: `make proof N=<N>`.

## Модель

`opencode.jsonc` задаёт `opencode-go/deepseek-v4.1-flash` для проекта и субагентов. Без `#variant` включается дефолтный режим размышлений. Поменяй модель под свой провайдер.

## Лицензия

MIT — добавь `LICENSE`, если публикуешь.
