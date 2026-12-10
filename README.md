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

1. `planner` отдельно строит карту на GitHub (эпики, Project, milestone `MVP`) и отдельно расписывает эпик на задачи.
2. Роли делают переход и ставят следующий `state:*`: `ready → review → fix/approved`.
3. Следующий бот запускается по метке, а не по команде диспетчера.
4. `merge bot` мержит `none` и подзадачи эпика; `visual` и финальный PR смотрит человек.
5. Когда все дети закрыты, `epic-watch` ставит `state:epic-final`, finalizer собирает PR и пруф.
6. После трёх раундов `review: changes` reviewer ставит `state:escalated`, escalator объясняет человеку, что осталось.

Состояние живёт в метках GitHub. Детали — [agents/rules/events.md](agents/rules/events.md), роли — [agents/README.md](agents/README.md).

## Установка

Нужны Python 3.10+, Git и GitHub CLI (`gh`).

```bash
git clone https://github.com/BarminGeorge/OpenPipeline.git
cd OpenPipeline
python install.py --target ../my-project
```

Свои git-правила: добавь `--git-rules project` — установщик создаст `agents/rules/git.project.md` из дефолта и направит на него `agents/rules/git.md`.

Установщик спрашивает имя проекта, GitHub-логин человека, основную ветку и временную папку. Затем копирует `agents/`, `.github/`, корневые файлы и создаёт `pipeline.config.json`. Существующие файлы не перезаписываются без `--force`. Тесты, README шаблона и сам установщик в проект не копируются.

После установки:

1. `git config core.hooksPath .githooks` — включить git-хук против прямого push в основную ветку.
2. Заполнить раздел «Проект» в `AGENTS.md`: команды запуска, тестов и проверок.
3. Настроить триггеры по [agents/rules/events.md](agents/rules/events.md) и [agents/harness/README.md](agents/harness/README.md).
4. `python agents/labels.py --apply` — создать метки из `.github/labels.json`.
5. Подключить GitHub Project по `.github/project.json.example` — на нём живёт дорожная карта; нужны поле `Wave` и milestone `MVP`.
6. Проверить: `python -m compileall -q agents`, `python agents/check_docs.py`, затем `python agents/labels.py --check`.

## Что в проекте

```text
agents/
  planner/      role.md + skills/ (roadmap, plan-epic, grilling, task-authoring)
  author/       role.md + skills/ (author)
  reviewer/     role.md + skills/ (review)
  fixer/        role.md + skills/ (fix)
  finalizer/    role.md + skills/ (finalize-epic)
  escalator/    role.md + skills/ (escalate)
  shared/       skills/ (visual-proof, pr-review, pr-fix)
  rules/        пайплайн, события, git, GitHub и стиль текста
  harness/      примеры запуска: Orca, Claude Code, Codex, OpenCode, Actions
  *.py          task.py, merge.py, epic_watch.py, pr_guard.py, proof.py, ...
.github/        формы задачи/эпика/бага, PR-шаблон, метки, workflows
AGENTS.md       универсальная точка входа для любого harness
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
python agents/task.py stage 12 review
python agents/task.py stage 12 fix
python agents/task.py stage 12 approved
python agents/task.py stage 12 escalated
```

## Harness

Ядро не зависит от harness: `AGENTS.md`, `agents/<role>/role.md`, `agents/rules/`, `agents/<role>/skills/` и `agents/shared/skills/` — обычный Markdown. Бот запускается по метке и получает issue/PR из события.

Примеры привязки триггеров к Orca Bots, Claude Code, Codex и OpenCode — [agents/harness/](agents/harness/README.md). Глобальные лимиты (`max_writers`, `max_reviewers`, `max_epics`) задаются в настройках триггеров.

## Команды

- `python agents/task.py stage <N> <stage>` — сменить состояние.
- `python agents/merge.py --issue <issue>` или `python agents/merge.py --pr <PR>` — merge bot.
- `python agents/epic_watch.py --issue <issue>` — проверить, закрыт ли эпик.
- `python agents/proof.py --issue <N>`, `python agents/roadmap.py --sync`, `python agents/labels.py --check`.
- Полный список — `python agents/task.py --help`.

## Настройки

`pipeline.config.json` — настройки данных проекта:

- `human` — GitHub-логин, которому назначается задача или PR.
- `areas` — значения `Area` в формах и Project.
- `protected_paths` и `protected_prefixes` — файлы пайплайна; их правка требует `scope:override`.
- `visual_proof_required_for` — пути, где `Visual proof: none` запрещён.
- `reviewed_assets` — префиксы путей, куда генератор может добавлять новые бинарные файлы.
- `build_artifacts` — артефакты сборки, которые PR guard не пускает в diff.

Git-конвенции: `agents/rules/git.md` — единственная точка входа. Установщик ставит ссылку на `git.default.md` (правила шаблона) или на `git.project.md` (свои правила).

## Улучшения шаблона

Шаблон — MIT: форкай и меняй под свой проект. Если улучшаешь сам пайплайн (`agents/`, workflows, `install.py`), отправь изменение PR в этот репозиторий. В инициализированном проекте эта просьба лежит в `agents/CONTRIBUTING.md` и `agents/LICENSE`, для разработки самого шаблона — [CONTRIBUTING.md](CONTRIBUTING.md).

## Лицензия

[MIT](LICENSE). PR с улучшениями пайплайна приветствуются.
