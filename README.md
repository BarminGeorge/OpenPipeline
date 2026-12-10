# OpenPipeline

Переносимый пайплайн для проектов с ИИ-агентами: роли, скиллы, GitHub Issues как контракт, метки как состояние, события как триггеры, PR guard и визуальная приёмка. Без привязки к стеку, модели и harness.

## Как это работает

```mermaid
flowchart LR
    P["planner"] -->|"state:ready"| A["author"]
    A -->|"state:review"| R["reviewer"]
    R -->|"state:approved"| M["merge bot"]
    R -->|"state:fix"| F["fixer"]
    F -->|"state:review"| R
    R -->|"3-й changes"| E["escalator"]
    M -->|"все дети закрыты"| W["epic-watch"]
    W -->|"state:epic-final"| Z["finalizer"]
    Z -->|"needs-human"| H(["человек"])
    H -->|"merge финального PR"| D[("готово")]
    H -->|"state:rework"| P
```

1. `planner` превращает запрос в карту проекта и задачи GitHub.
2. Роли делают переход и ставят следующий `state:*`: `ready → review → fix/approved`.
3. Следующий бот запускается по метке, а не по команде диспетчера.
4. `merge bot` мержит `none` и подзадачи эпика; `visual` и финальный PR смотрит человек.
5. Когда все дети закрыты, `epic-watch` ставит `state:epic-final`, finalizer собирает PR и пруф.
6. После трёх раундов `review: changes` reviewer ставит `state:escalated`, escalator объясняет человеку, что осталось.

Состояние живёт в метках GitHub. Детали — [agents/rules/events.md](agents/rules/events.md), роли — [agents/README.md](agents/README.md).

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
3. Настроить триггеры по [agents/rules/events.md](agents/rules/events.md) и [agents/harness/README.md](agents/harness/README.md).
4. `make labels-sync` — создать метки из `.github/labels.json`.
5. По желанию подключить GitHub Project по `.github/project.json.example`.
6. Проверить: `make check`, затем `make labels-check`.

## Что в проекте

```text
agents/
  planner/      role.md + skills/ (plan-change, roadmap, grilling, task-authoring)
  author/       role.md + skills/ (author)
  reviewer/     role.md + skills/ (review)
  fixer/        role.md + skills/ (fix)
  finalizer/    role.md + skills/ (finalize-epic)
  escalator/    role.md + skills/ (escalate)
  shared/       skills/ (visual-proof, pr-review, pr-fix)
  rules/        пайплайн, события, git, GitHub и стиль текста
  harness/      примеры запуска: Orca, Claude Code, Codex, OpenCode, Actions
  roadmap.md    карта MVP
  *.py          task.py, merge.py, epic_watch.py, pr_guard.py, proof.py, ...
.github/        формы задачи/эпика/бага, PR-шаблон, метки, workflows
AGENTS.md       универсальная точка входа для любого harness
Makefile        команды задач, событий и проверок
pipeline.config.json
```

Тесты лежат в `tests/` этого репозитория и проверяют скрипты. При инициализации проекта они не копируются.

## Состояния и роли

- `state:triage` — новая задача.
- `state:ready` — можно брать `author`.
- `state:review` — нужен `reviewer`.
- `state:fix` — нужен `fixer`.
- `state:approved` — нужен merge bot.
- `state:epic-final` — нужен finalizer.
- `state:rework` — planner разбирает отклонённый финальный PR.
- `state:escalated` — три раунда не сошлись, нужен escalator.
- `needs-human` — человек должен решить.

Роль меняет состояние командой и этим закрывает свой exit criteria:

```powershell
make task-stage N=12 STAGE=review
make task-stage N=12 STAGE=fix
make task-stage N=12 STAGE=approved
make task-stage N=12 STAGE=escalated
```

## Harness

Ядро не зависит от harness: `AGENTS.md`, `agents/<role>/role.md`, `agents/rules/`, `agents/<role>/skills/` и `agents/shared/skills/` — обычный Markdown. Бот запускается по метке и получает issue/PR из события.

Примеры привязки триггеров к Orca Bots, Claude Code, Codex и OpenCode — [agents/harness/](agents/harness/README.md). Глобальные лимиты (`max_writers`, `max_reviewers`, `max_epics`) задаются в настройках триггеров.

## Команды

- `make task-stage N=<N> STAGE=<stage>` — сменить состояние.
- `make merge N=<issue>` или `make merge PR=<PR>` — merge bot.
- `make epic-watch N=<issue>` — проверить, закрыт ли эпик.
- `make check`, `make proof N=<N>`, `make roadmap`, `make labels-check`.
- Полный список — `make help`.

## Настройки

`pipeline.config.json` — единственное место с настройками проекта:

- `human` — GitHub-логин, которому назначается задача или PR.
- `areas` — значения `Area` в формах и Project.
- `protected_paths` и `protected_prefixes` — файлы пайплайна; их правка требует `scope:override`.
- `visual_proof_required_for` — пути, где `Visual proof: none` запрещён.
- `reviewed_assets` — префиксы путей, куда генератор может добавлять новые бинарные файлы.
- `build_artifacts` — артефакты сборки, которые PR guard не пускает в diff.

## Улучшения шаблона

Шаблон — MIT: форкай и меняй под свой проект. Если улучшаешь сам пайплайн (`agents/`, workflows, `Makefile`, `install.py`), отправь изменение PR в этот репозиторий. В инициализированном проекте эта просьба лежит в `agents/CONTRIBUTING.md` и `agents/LICENSE`, для разработки самого шаблона — [CONTRIBUTING.md](CONTRIBUTING.md).

## Лицензия

[MIT](LICENSE). PR с улучшениями пайплайна приветствуются.
