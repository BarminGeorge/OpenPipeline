# OpenPipeline

Переносимый пайплайн для проектов с ИИ-агентами: роли, скиллы, GitHub Issues как контракт, claim-протокол, PR guard и визуальная приёмка. Без привязки к стеку, модели и harness.

## Как это работает

```mermaid
flowchart TD
    H(["Человек: цель проекта"]) --> P["planner<br/>roadmap → grilling → задачи"]
    P -->|"эпик + задачи<br/>state:ready"| GH[("GitHub Issues<br/>контракт и очередь")]
    GH --> C["conductor<br/>claims, очередь, merge-гейт"]
    C -->|"job: author"| A["author<br/>ветка + PR"]
    A -->|"PR: Closes #N"| C
    C -->|"job: reviewer"| R["reviewer<br/>вердикт"]
    R -->|"review: changes"| C
    C -->|"job: fixer"| F["fixer<br/>исправления"]
    F --> R
    C -->|"approve + зелёные проверки"| M[("ветка эпика / main")]
    C -->|"нужен человек"| H
    H -->|"review / merge финального PR"| C
```

1. `planner` превращает запрос в карту проекта и задачи GitHub.
2. `conductor` — обычный Python-процесс: читает GitHub, ставит claim, запускает роль и записывает результат.
3. `author` делает задачу до PR, `reviewer` проверяет, `fixer` разбирает замечания.
4. Финальный PR эпика смотрит человек: смотрит визуальный пруф и мержит.
5. Отклонённый финальный PR переделывается в той же ветке: кондуктор запускает `planner` в rework.

Состояние живёт в метках GitHub: `state:triage → state:ready → state:review`, работа — в `claim:<роль>`. Подробности — [agents/rules/agent-pipeline.md](agents/rules/agent-pipeline.md), запуск — [agents/rules/conductor.md](agents/rules/conductor.md).

## Установка

Нужны Python 3.10+, Git, GitHub CLI (`gh`) и `make`.

```bash
git clone https://github.com/BarminGeorge/OpenPipeline.git
cd OpenPipeline
python install.py --target ../my-project
```

Установщик спрашивает имя проекта, GitHub-логин человека, основную ветку и временную папку. Затем копирует `agents/`, `.github/`, корневые файлы и создаёт `pipeline.config.json`. Существующие файлы не перезаписываются без `--force`. Тесты, README шаблона и сам установщик в проект не копируются.

После установки:

1. `make setup` — включить git-хук против прямого push в основную ветку.
2. Заполнить раздел «Проект» в `AGENTS.md` и добавить свои fmt/lint/test в `Makefile`.
3. Выбрать harness и настроить запуск по [agents/harness/README.md](agents/harness/README.md).
4. `make labels-sync` — создать метки из `.github/labels.json`.
5. По желанию подключить GitHub Project по `.github/project.json.example`.
6. `make conductor-dry` — проверить план, затем `make conductor-once` или `make conductor`.
7. Проверить: `make check`.

## Что в проекте

```text
agents/
  planner/      role.md + skills/ (plan-change, roadmap, grilling, task-authoring)
  author/       role.md + skills/ (author)
  reviewer/     role.md + skills/ (review)
  fixer/        role.md + skills/ (fix)
  shared/       skills/ (visual-proof, pr-review, pr-fix)
  rules/        пайплайн, кондуктор, git, GitHub и стиль текста
  harness/      примеры запуска: Orca, Claude Code, Codex, OpenCode
  roadmap.md    карта MVP
  conductor.py  очередь, claims, запуск ролей и merge-гейт
  *.py          task.py, pr_guard.py, check_docs.py, proof.py, labels.py, roadmap.py
.github/        формы задачи/эпика/бага, PR-шаблон, метки, workflows
AGENTS.md       универсальная точка входа для любого harness
Makefile        команды задач, кондуктора и проверок
pipeline.config.json
```

Тесты лежат в `tests/` этого репозитория и проверяют скрипты. При инициализации проекта они не копируются.

## Роли и кондуктор

Роль запускает кондуктор и передаёт job-файл: `role`, `issue`, `pr`, `base`, `note`. Агент читает `agents/<role>/role.md`, правила и скиллы, делает один переход и завершается.

- `planner` — человек → roadmap → задачи.
- `author` — issue → тесты → код → PR.
- `reviewer` — чистое ревью PR.
- `fixer` — валидация замечаний и исправления.
- `conductor` — не роль и не LLM-сессия: очередь, claim, запуск ролей, merge и human handoff.

Диспетчера в схеме нет: его работу делает кондуктор.

Полезные команды: `make conductor-dry`, `make conductor-once`, `make check`, `make proof N=<N>`, `make roadmap`, `make labels-check`. Полный список — `make help`.

## Harness

Кондуктор не знает, какой harness исполняет роль. Он пишет job-файл и вызывает `PIPELINE_LAUNCH_COMMAND` или webhook. Примеры для Orca, Claude Code, Codex и OpenCode — [agents/harness/](agents/harness/README.md).

Ядро — обычный Markdown: `AGENTS.md`, `agents/<role>/role.md`, `agents/rules/`, `agents/<role>/skills/` и `agents/shared/skills/`. Никакой harness-специфичной конфигурации в ядре нет.

## Настройки

`pipeline.config.json` — единственное место с настройками проекта:

- `human` — GitHub-логин, которому назначается задача или PR при передаче человеку.
- `areas` — значения `Area` в формах и Project.
- `protected_paths` и `protected_prefixes` — файлы пайплайна; их правка требует `scope:override`.
- `visual_proof_required_for` — пути, где `Visual proof: none` запрещён.
- `reviewed_assets` — префиксы путей, куда генератор может добавлять новые бинарные файлы.
- `build_artifacts` — артефакты сборки, которые PR guard не пускает в diff.

Переменные кондуктора — `PIPELINE_CONDUCTOR_*`, `PIPELINE_LAUNCH_*` и `PIPELINE_NOTIFIER_TOKEN`; они описаны в [agents/rules/conductor.md](agents/rules/conductor.md).

## Улучшения шаблона

Шаблон — MIT: форкай и меняй под свой проект. Если улучшаешь сам пайплайн (`agents/`, workflows, `Makefile`, `install.py`), отправь изменение PR в этот репозиторий. В инициализированном проекте эта просьба лежит в `agents/CONTRIBUTING.md` и `agents/LICENSE`, для разработки самого шаблона — [CONTRIBUTING.md](CONTRIBUTING.md).

## Лицензия

[MIT](LICENSE). PR с улучшениями пайплайна приветствуются.
