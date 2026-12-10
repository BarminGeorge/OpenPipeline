# Agent pipeline template

Переносимый пайплайн для проектов с ИИ-агентами: роли, скиллы, GitHub Issues как контракт, claim-протокол, PR guard и визуальная приёмка. Без привязки к стеку и провайдеру модели.

## Как это работает

```mermaid
flowchart TD
    H(["Человек: цель проекта"]) --> P["planner<br/>grilling → roadmap → задачи"]
    P -->|"эпик + задачи<br/>state:ready"| GH[("GitHub Issues<br/>контракт и очередь")]
    GH --> D["dispatcher<br/>claim:dispatcher"]
    D -->|"author"| A["author<br/>ветка + PR"]
    A -->|"PR: Closes #N"| R{"reviewer<br/>claim:reviewer"}
    R -->|"review: changes"| F["fixer<br/>claim:fixer"]
    F -->|"исправления"| R
    R -->|"review: approve"| CI{"CI + PR guard"}
    CI -->|"red"| A
    CI -->|"green"| D
    D -->|"все дети готовы"| E["финальный PR эпика"]
    E -->|"needs-human"| H
    H -->|"merge"| M[("default branch")]
```

1. `planner` превращает запрос в карту проекта и задачи GitHub.
2. `dispatcher` ведёт эпик: берёт детей из очереди, запускает роли и обновляет таблицу эпика.
3. `author` делает задачу до PR, `reviewer` проверяет, `fixer` разбирает замечания.
4. Финальный PR эпика смотрит человек: смотрит визуальный пруф и мержит.
5. Отклонённый PR переделывается в той же ветке командой `/rework <эпик>`.

Состояние живёт в метках GitHub: `state:triage → state:ready → state:review`, работа — в `claim:<роль>`. Протухшие claim снимает workflow `claims.yml`. Подробности — [agents/rules/agent-pipeline.md](agents/rules/agent-pipeline.md).

## Установка

Нужны Python 3.10+, Git, GitHub CLI (`gh`) и `make`.

```bash
git clone https://github.com/BarminGeorge/agent-pipeline-template.git
cd agent-pipeline-template
python install.py --target ../my-project
```

Установщик спрашивает имя проекта, GitHub-логин человека, основную ветку и временную папку. Затем копирует `agents/`, `.github/`, корневые файлы и создаёт `pipeline.config.json`. Существующие файлы не перезаписываются без `--force`. Тесты, README шаблона и сам установщик в проект не копируются.

После установки:

1. `make setup` — включить git-хук против прямого push в основную ветку.
2. Заполнить раздел «Проект» в `AGENTS.md` и добавить свои fmt/lint/test в `Makefile`.
3. Выбрать модель в `opencode.jsonc` (по умолчанию модель не задана).
4. `make labels-sync` — создать метки из `.github/labels.json`.
5. По желанию подключить GitHub Project по `.github/project.json.example`.
6. Проверить: `make check` и `make roadmap`.

## Что в проекте

```text
agents/
  planner/      role.md + skills/ (plan-change, roadmap, grilling, task-authoring)
  dispatcher/   role.md + skills/ (execute-tasks, dispatch)
  author/       role.md + skills/ (author)
  reviewer/     role.md + skills/ (review)
  fixer/        role.md + skills/ (fix)
  shared/       skills/ (visual-proof, pr-review, pr-fix)
  rules/        пайплайн, git, GitHub и стиль текста
  commands/     /rework
  roadmap.md    карта MVP
  CONTRIBUTING.md  как отправить улучшение пайплайна в upstream
  *.py          task.py, pr_guard.py, check_docs.py, proof.py, labels.py, roadmap.py
.github/        формы задачи/эпика/бага, PR-шаблон, метки, workflows
opencode.jsonc  агенты, скиллы и команда /rework
AGENTS.md       точка входа для агента
Makefile        команды задач и проверок
pipeline.config.json
```

Тесты лежат в `tests/` этого репозитория и проверяют скрипты. При инициализации проекта они не копируются.

## Роли и запуск

Роль задаёт первое сообщение человека: `роль: <planner|dispatcher|author|reviewer|fixer>`. Её также можно выбрать агентом в OpenCode. Агенты описаны в `opencode.jsonc`, их system-промпт — `agents/<роль>/role.md`.

- Планирование: `plan-change` → `planner` → `roadmap` → эпик и задачи.
- Исполнение: `execute-tasks` → `dispatcher` на номер эпика.
- Человек получает задачу через assignee: `make task-human N=<N>`; PR — `make pr-human N=<N>`.
- Отклонённый финальный PR эпика: `/rework <эпик>`.

Полезные команды: `make check`, `make proof N=<N>`, `make roadmap`, `make labels-check`. Полный список — `make help`.

## Настройки

`pipeline.config.json` — единственное место с настройками проекта:

- `human` — GitHub-логин, которому назначается задача или PR при передаче человеку.
- `areas` — значения `Area` в формах и Project.
- `protected_paths` и `protected_prefixes` — файлы пайплайна; их правка требует `scope:override`.
- `visual_proof_required_for` — пути, где `Visual proof: none` запрещён.
- `reviewed_assets` — префиксы путей, куда генератор может добавлять новые бинарные файлы.
- `build_artifacts` — артефакты сборки, которые PR guard не пускает в diff.

## Улучшения шаблона

Шаблон — MIT: форкай и меняй под свой проект. Если улучшаешь сам пайплайн (`agents/`, workflows, `opencode.jsonc`, `Makefile`, `install.py`), отправь изменение PR в этот репозиторий. В инициализированном проекте эта просьба лежит в `agents/CONTRIBUTING.md` и `agents/LICENSE`, для разработки самого шаблона — [CONTRIBUTING.md](CONTRIBUTING.md).

## Лицензия

[MIT](LICENSE). PR с улучшениями пайплайна приветствуются.
