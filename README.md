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

Полная машина состояний и триггеры — [OpenPipeline/rules/events.md](OpenPipeline/rules/events.md#переходы), роли — [OpenPipeline/README.md](OpenPipeline/README.md).

## Установка и обновление одной командой

Нужны Bash 4+, Git, GitHub CLI (`gh`) и `jq`; для скриншотов и видео — `OpenPipeline/pipeline attach` (стандартный `gh` не умеет `--attach`). Python не нужен.

Из любой папки целевого Git-репозитория выполни в Bash или Git Bash

```bash
curl -fsSL https://raw.githubusercontent.com/BarminGeorge/OpenPipeline/main/OpenPipeline/update.sh | bash
```

Команда загружает текущую `main` во временный каталог и запускает установщик. Проверь источник перед запуском. В корне проекта появятся `OpenPipeline/`, файлы GitHub и адаптеры. Вложенного репозитория не будет. Для первого запуска имя берётся из каталога, ветка из `origin/HEAD` (запасной вариант `main`), логин из `gh`. Проверь их в `pipeline.config.json`.

Из корня уже установленного проекта достаточно

```bash
bash OpenPipeline/pipeline update
```

- Добавь `OpenPipeline/.managed` в Git вместе с установкой. В нём хеши поставленных файлов. При следующем запуске обновятся файлы без локальных правок. Строки `skip` укажут на расхождения, которые нужно сверить вручную.
- Конфигурация проекта, `.gitignore`, указатель Git-правил и `git.project.md` сохраняются. Скиллы и правила хранятся в `OpenPipeline/`. Адаптеры содержат описание и путь к исходнику.
- При переходе с `agents/` установщик сверяет общие файлы с последним шаблоном до переименования и переносит `git.project.md`. Старую папку оставляет для сравнения. Проверь свои ссылки и внешние триггеры. Для существующей Orca повтори `bash OpenPipeline/pipeline orca setup`, чтобы заменить пути в автоматизациях.
- Команда не делает commit, push или настройку удалённого репозитория. Для своего форка задай `OPENPIPELINE_SOURCE` с адресом Git-репозитория и веткой `main`.

## Мониторинг и самоанализ

После установки включены локальная запись событий CLI, публикация сводки в GitHub и анализ через [optimizer](OpenPipeline/optimizer/role.md). Настройки применяются и к проектам со старым конфигом. Чтобы отключить публикацию до первого перехода, добавь в `pipeline.config.json` поле `"monitoring": {"publish": false}`.

```bash
OpenPipeline/pipeline trace 42 --markdown
OpenPipeline/pipeline optimize --json
OpenPipeline/pipeline optimize --last
```

[Что записывается, когда отправляется комментарий и как отключить мониторинг](OpenPipeline/monitoring.md). Для подключения расписания к существующей Orca после обновления выполни `bash OpenPipeline/pipeline orca setup`.

## Автонастройка Orca

Для установленного проекта запусти `bash OpenPipeline/pipeline orca setup --bot pipeline`. При первой установке из локальной копии можно сразу выполнить `bash install.sh --target ../my-project --orca --bot pipeline`. Для каждого проекта выбери отдельное имя бота. [Инструкция по созданию бота, подключению webhook и проверке цепочки](OpenPipeline/harness/orca.md).

## Установка из локальной копии

```bash
git clone https://github.com/BarminGeorge/OpenPipeline.git
cd OpenPipeline
bash install.sh --target ../my-project
```

Для обновления из локальной копии используй `bash install.sh --target ../my-project --update`.

Свои git-правила: добавь `--git-rules project` — установщик создаст `OpenPipeline/rules/git.project.md` из дефолта и направит на него `OpenPipeline/rules/git.md`.

Установщик спрашивает имя проекта, GitHub-логин человека, основную ветку и временную папку. Затем копирует `OpenPipeline/`, `.github/`, добавляет `.gitignore`, создаёт `pipeline.config.json`, тонкий `AGENTS.md`, кросс-харнес `.agents/skills/` и по умолчанию `opencode.jsonc`. Флаги `--claude`, `--codex`, `--antigravity` (или `--all-harnesses`) добавляют `.claude/`, `.codex/` и `.agents/`-адаптер Antigravity. Существующие файлы не перезаписываются без `--force`. Тесты, README шаблона и сам установщик в проект не копируются.

После установки:

1. Проверить `AGENTS.md` и `.agents/` — установщик уже создал кросс-харнес карту; добавь свои инструкции для агентов под свой harness.
2. Настроить триггеры по [OpenPipeline/rules/events.md](OpenPipeline/rules/events.md) и [OpenPipeline/harness/README.md](OpenPipeline/harness/README.md).
3. `OpenPipeline/pipeline labels --apply` — создать метки из `.github/labels.json`.
4. `OpenPipeline/pipeline protect --apply` — закрыть основную ветку: только PR, обязательные `pr-guard` и `CI`, без force-push. Без этого агенты могут пушить в `main`, а merge bot — мержить без проверок.
5. Подключить GitHub Project по `.github/project.json.example` — на нём живёт дорожная карта; нужны поле `Wave` и milestone `MVP`.
6. Проверить: `OpenPipeline/pipeline check-docs`, затем `OpenPipeline/pipeline labels --check`.

## Что в проекте

```text
OpenPipeline/          роли, правила, скиллы, harness и CLI
.agents/         кросс-харнес скиллы/правила и hooks (создаёт install.sh)
.claude/ .codex/ адаптеры по флагам --claude/--codex
.github/        формы задачи/эпика/бага, PR-шаблон, метки, workflows
pipeline.config.json
```

Кросс-харнес карта — `AGENTS.md`; Antigravity дополнительно читает `GEMINI.md` и `.agents/`.

Тесты лежат в `tests/` этого репозитория и проверяют скрипты. Отдельно `tests/eval/run.sh` проходит путь «автор → ревьюер» на временном репозитории. При инициализации проекта они не копируются. Запуск: `bash tests/run.sh` и `bash tests/eval/run.sh`.

## Состояния и роли

Состояния — метки `state:*` и `needs-human`; полный список, переходы и триггеры — [events.md](OpenPipeline/rules/events.md#состояния). Роль меняет состояние командой и этим закрывает свои критерии выхода:

```bash
OpenPipeline/pipeline stage 12 review
OpenPipeline/pipeline stage 12 fix
OpenPipeline/pipeline stage 12 approved
OpenPipeline/pipeline stage 12 escalated
```

## Harness

Ядро не зависит от harness: `OpenPipeline/<role>/role.md`, `OpenPipeline/rules/`, `OpenPipeline/<role>/skills/` и `OpenPipeline/shared/skills/` — обычный Markdown. Установщик дополнительно создаёт `.agents/skills/`, тонкий `AGENTS.md` и адаптеры под выбранные harness. Бот запускается по метке и получает issue/PR из события.

Примеры привязки триггеров к Orca Bots, Claude Code, Codex и OpenCode — [OpenPipeline/harness/](OpenPipeline/harness/README.md). Запуск без домашней папки и секретов — [OpenPipeline/harness/sandbox.md](OpenPipeline/harness/sandbox.md). Глобальные лимиты (`max_writers`, `max_reviewers`, `max_epics`) задаются в настройках триггеров; в Orca `max_writers` из `pipeline.config.json` ограничивает `sweep`.

## Команды

- `OpenPipeline/pipeline stage <N> <stage>` — сменить состояние.
- `OpenPipeline/pipeline plan-check <эпик>` — проверить граф зависимостей детей эпика: линейная цепочка, слишком длинный критический путь и пересечение `Scope` у параллельных (несвязанных `blocked-by`) задач не проходят; пересечение у последовательных задач — предупреждение.
- `OpenPipeline/pipeline sweep [--max-launch N] [--max-writers N]` — переиграть текущие `state:*` без claim с ограничением пачки запусков и числа одновременных авторов.
- `OpenPipeline/pipeline contract <N>` — проверить обязательные поля контракта до claim/promote.
- `OpenPipeline/pipeline brief <N> [--role R]` — компактный старт сессии: контракт, следующий шаг и файлы для чтения.
- `OpenPipeline/pipeline verify --issue <N>` — прогнать `Verify`, записать лог с sha и кодом выхода.
- `OpenPipeline/pipeline rules --check` — сверить таблицы состояний с `OpenPipeline/rules/state-machine.json`; `--write` обновляет блок.
- `OpenPipeline/pipeline lessons --check` — проверить журнал уроков и ссылки на тесты.
- `OpenPipeline/pipeline check-skills` и `OpenPipeline/pipeline check-rules` — проверить метаданные скиллов и ссылки ролей.
- `OpenPipeline/pipeline fail <N> --note "<причина>"` — сбой роли: снять claim и позвать человека.
- `OpenPipeline/pipeline protect --apply` — правила защиты основной ветки (PR + проверки).
- `OpenPipeline/pipeline merge --issue <issue>` или `OpenPipeline/pipeline merge --pr <PR>` — merge bot.
- `OpenPipeline/pipeline epic-watch --issue <issue>` — проверить, закрыт ли эпик.
- `OpenPipeline/pipeline proof --issue <N>`, `OpenPipeline/pipeline attach --file <файл>`, `OpenPipeline/pipeline roadmap --sync`, `OpenPipeline/pipeline labels --check`.
- Полный список — `OpenPipeline/pipeline --help`.

## Настройки

`pipeline.config.json` — настройки данных проекта:

- `human` — GitHub-логин, которому назначается задача или PR.
- `areas` — значения `Area` в формах и Project.
- `protected_paths` и `protected_prefixes` — файлы пайплайна; их правка требует `scope:override`.
- `visual_proof_required_for` — пути, где `Visual proof: none` запрещён.
- `reviewed_assets` — префиксы путей, куда генератор может добавлять новые бинарные файлы.
- `build_artifacts` — артефакты сборки, которые PR guard не пускает в diff.
- `require_checks` — считать ли PR без checks незамерженным (`true` в шаблоне). Проект без CI/Actions ставит `false`; без ключа сохраняется прежнее поведение (`false`).
- `claim_ttl_hours` — сколько часов без активности ждать перед освобождением задачи. По умолчанию 2. Проверка запускается каждые 15 минут.
- `required_checks` — job'ы, которые `OpenPipeline/pipeline protect --apply` делает обязательными на основной ветке.
- `overlap_policy` — `block` (по умолчанию) запрещает claim при пересечении `Scope`, `warn` только предупреждает.
- `max_writers` — сколько авторов может работать одновременно; `sweep` не запускает новых `author` сверх лимита, `0` — без лимита.
- `models` — harness и модель по ролям: `default`, роль, `docs` для `author-docs` (issue type `Docs`) или `visual` для `author-visual` (issue type `Visual`); `{ "harness": "opencode", "model": "…" }` или `{ "harness": "codex", "model": "…" }`. OpenCode-модели установщик переносит в `opencode.jsonc`, Codex-роли запускает Orca router через `codex exec`. Пример — [OpenPipeline/harness/opencode.md](OpenPipeline/harness/opencode.md#модели-по-ролям).

Git-конвенции: `OpenPipeline/rules/git.md` — единственная точка входа. Установщик ставит ссылку на `git.default.md` (правила шаблона) или на `git.project.md` (свои правила).

## Улучшения шаблона

Шаблон — MIT: форкай и меняй под свой проект. Если улучшаешь сам пайплайн (`OpenPipeline/`, workflows, `install.sh`), отправь изменение PR в этот репозиторий. В инициализированном проекте эта просьба лежит в `OpenPipeline/CONTRIBUTING.md` и `OpenPipeline/LICENSE`, для разработки самого шаблона — [CONTRIBUTING.md](CONTRIBUTING.md).

## Лицензия

[MIT](LICENSE). PR с улучшениями пайплайна приветствуются.
