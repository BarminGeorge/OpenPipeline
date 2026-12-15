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

1. `planner` строит карту на GitHub (эпики, Project, milestone `MVP`) и расписывает эпик на задачи.
2. Роль получает событие, делает один переход и ставит следующий `state:*`: `ready → review → fix/approved`. Следующий бот запускается по метке.
3. `merge bot` мержит `none` и подзадачи эпика; `visual` и финальный PR смотрит человек. После трёх `review: changes` задача уходит в `state:escalated`.

Полная машина состояний и триггеры — [agents/rules/events.md](agents/rules/events.md#переходы), роли — [agents/README.md](agents/README.md).

## Установка

Нужны Bash 4+, Git, GitHub CLI (`gh`) и `jq`; для скриншотов и видео — `agents/pipeline attach` (стандартный `gh` не умеет `--attach`). Python не нужен.

```bash
git clone https://github.com/BarminGeorge/OpenPipeline.git
cd OpenPipeline
bash install.sh --target ../my-project
```

Свои git-правила: добавь `--git-rules project` — установщик создаст `agents/rules/git.project.md` из дефолта и направит на него `agents/rules/git.md`.

Установщик спрашивает имя проекта, GitHub-логин человека, основную ветку и временную папку. Затем копирует `agents/`, `.github/`, добавляет `.gitignore`, создаёт `pipeline.config.json`, тонкий `AGENTS.md`, кросс-харнес `.agents/skills/` и по умолчанию `opencode.jsonc`. Флаги `--claude`, `--codex`, `--antigravity` (или `--all-harnesses`) добавляют `.claude/`, `.codex/` и `.agents/`-адаптер Antigravity. Существующие файлы не перезаписываются без `--force`. Тесты, README шаблона и сам установщик в проект не копируются.

После установки:

1. Проверить `AGENTS.md` и `.agents/` — установщик уже создал кросс-харнес карту; добавь свои инструкции для агентов под свой harness.
2. Настроить триггеры по [agents/rules/events.md](agents/rules/events.md) и [agents/harness/README.md](agents/harness/README.md).
3. `agents/pipeline labels --apply` — создать метки из `.github/labels.json`.
4. `agents/pipeline protect --apply` — закрыть основную ветку: только PR, обязательные `pr-guard` и `CI`, без force-push. Без этого агенты могут пушить в `main`, а merge bot — мержить без проверок.
5. Подключить GitHub Project по `.github/project.json.example` — на нём живёт дорожная карта; нужны поле `Wave` и milestone `MVP`.
6. Проверить: `agents/pipeline check-docs`, затем `agents/pipeline labels --check`.

## Что в проекте

```text
agents/          роли, правила, скиллы, harness и CLI
.agents/         кросс-харнес скиллы/правила и hooks (создаёт install.sh)
.claude/ .codex/ адаптеры по флагам --claude/--codex
.github/        формы задачи/эпика/бага, PR-шаблон, метки, workflows
pipeline.config.json
```

Кросс-харнес карта — `AGENTS.md`; Antigravity дополнительно читает `GEMINI.md` и `.agents/`.

Тесты лежат в `tests/` этого репозитория и проверяют скрипты. Отдельно `tests/eval/run.sh` проходит путь «автор → ревьюер» на временном репозитории. При инициализации проекта они не копируются. Запуск: `bash tests/run.sh` и `bash tests/eval/run.sh`.

## Состояния и роли

Состояния — метки `state:*` и `needs-human`; полный список, переходы и триггеры — [events.md](agents/rules/events.md#состояния). Роль меняет состояние командой и этим закрывает свои критерии выхода:

```bash
agents/pipeline stage 12 review
agents/pipeline stage 12 fix
agents/pipeline stage 12 approved
agents/pipeline stage 12 escalated
```

## Harness

Ядро не зависит от harness: `agents/<role>/role.md`, `agents/rules/`, `agents/<role>/skills/` и `agents/shared/skills/` — обычный Markdown. Установщик дополнительно создаёт `.agents/skills/`, тонкий `AGENTS.md` и адаптеры под выбранные harness. Бот запускается по метке и получает issue/PR из события.

Примеры привязки триггеров к Orca Bots, Claude Code, Codex и OpenCode — [agents/harness/](agents/harness/README.md). Запуск без домашней папки и секретов — [agents/harness/sandbox.md](agents/harness/sandbox.md). Глобальные лимиты (`max_writers`, `max_reviewers`, `max_epics`) задаются в настройках триггеров; в Orca `max_writers` из `pipeline.config.json` ограничивает `sweep`.

## Команды

- `agents/pipeline stage <N> <stage>` — сменить состояние.
- `agents/pipeline plan-check <эпик>` — проверить граф зависимостей детей эпика: линейная цепочка, слишком длинный критический путь и пересечение `Scope` у параллельных (несвязанных `blocked-by`) задач не проходят; пересечение у последовательных задач — предупреждение.
- `agents/pipeline sweep [--max-launch N] [--max-writers N]` — переиграть текущие `state:*` без claim с ограничением пачки запусков и числа одновременных авторов.
- `agents/pipeline contract <N>` — проверить обязательные поля контракта до claim/promote.
- `agents/pipeline brief <N> [--role R]` — компактный старт сессии: контракт, следующий шаг и файлы для чтения.
- `agents/pipeline verify --issue <N>` — прогнать `Verify`, записать лог с sha и кодом выхода.
- `agents/pipeline rules --check` — сверить таблицы состояний с `agents/rules/state-machine.json`; `--write` обновляет блок.
- `agents/pipeline lessons --check` — проверить журнал уроков и ссылки на тесты.
- `agents/pipeline check-skills` и `agents/pipeline check-rules` — проверить метаданные скиллов и ссылки ролей.
- `agents/pipeline fail <N> --note "<причина>"` — сбой роли: снять claim и позвать человека.
- `agents/pipeline protect --apply` — правила защиты основной ветки (PR + проверки).
- `agents/pipeline merge --issue <issue>` или `agents/pipeline merge --pr <PR>` — merge bot.
- `agents/pipeline epic-watch --issue <issue>` — проверить, закрыт ли эпик.
- `agents/pipeline proof --issue <N>`, `agents/pipeline attach --file <файл>`, `agents/pipeline roadmap --sync`, `agents/pipeline labels --check`.
- Полный список — `agents/pipeline --help`.

## Настройки

`pipeline.config.json` — настройки данных проекта:

- `human` — GitHub-логин, которому назначается задача или PR.
- `areas` — значения `Area` в формах и Project.
- `protected_paths` и `protected_prefixes` — файлы пайплайна; их правка требует `scope:override`.
- `visual_proof_required_for` — пути, где `Visual proof: none` запрещён.
- `reviewed_assets` — префиксы путей, куда генератор может добавлять новые бинарные файлы.
- `build_artifacts` — артефакты сборки, которые PR guard не пускает в diff.
- `require_checks` — считать ли PR без checks незамерженным (`true` в шаблоне). Проект без CI/Actions ставит `false`; без ключа сохраняется прежнее поведение (`false`).
- `required_checks` — job'ы, которые `agents/pipeline protect --apply` делает обязательными на основной ветке.
- `overlap_policy` — `block` (по умолчанию) запрещает claim при пересечении `Scope`, `warn` только предупреждает.
- `max_writers` — сколько авторов может работать одновременно; `sweep` не запускает новых `author` сверх лимита, `0` — без лимита.
- `models` — harness и модель по ролям: `default`, роль, `docs` для `author-docs` (issue type `Docs`) или `visual` для `author-visual` (issue type `Visual`); `{ "harness": "opencode", "model": "…" }` или `{ "harness": "codex", "model": "…" }`. OpenCode-модели установщик переносит в `opencode.jsonc`, Codex-роли запускает Orca router через `codex exec`. Пример — [agents/harness/opencode.md](agents/harness/opencode.md#модели-по-ролям).

Git-конвенции: `agents/rules/git.md` — единственная точка входа. Установщик ставит ссылку на `git.default.md` (правила шаблона) или на `git.project.md` (свои правила).

## Улучшения шаблона

Шаблон — MIT: форкай и меняй под свой проект. Если улучшаешь сам пайплайн (`agents/`, workflows, `install.sh`), отправь изменение PR в этот репозиторий. В инициализированном проекте эта просьба лежит в `agents/CONTRIBUTING.md` и `agents/LICENSE`, для разработки самого шаблона — [CONTRIBUTING.md](CONTRIBUTING.md).

## Лицензия

[MIT](LICENSE). PR с улучшениями пайплайна приветствуются.
