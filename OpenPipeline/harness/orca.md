# Orca

Orca запускает роли OpenPipeline тремя способами: webhook на события GitHub, расписание для `sweep` и ручной запуск через CLI. Все три работают на локальной Orca; удалённые paired host не поддерживаются.

## Почему webhook, а не `github.labeled`

Orca не запускает автоматизацию `github.labeled`, если метку поставил тот же аккаунт, под которым работает бот. Пайплайн ставит `state:*` сам через `gh`, поэтому событие не приходит.

Рабочая схема — webhook. GitHub отправляет сырой вызов на URL автоматизации, Orca не смотрит на автора события. Один webhook на `issues` заменяет все триггеры по меткам.

## Установка

В корне шаблона запусти установку. Для уже установленного проекта используй вторую команду из корня проекта.

```bash
bash install.sh --target ../my-project --orca --bot pipeline
bash OpenPipeline/pipeline orca setup --bot pipeline
```

1. Запусти локальную Orca версии 1.4.304 или новее и войди в Orca Cloud. `OpenPipeline/pipeline orca check --bot pipeline` проверяет CLI, runtime, наличие бота и доступ к Cloud.
2. Если бота ещё нет, setup дождётся Enter. В Orca выбери «Новый бот», имя `pipeline`, назначение «OpenPipeline worker: роли пайплайна по меткам GitHub», проект — целевой репозиторий, агент — OpenCode. Для каждого проекта используй отдельное имя и передавай его через `--bot`.
3. Когда появится запрос, нажми Copy URL на карточке `pipeline: router` **нужного бота** и нажми Enter в терминале. URL читается из буфера обмена. Не публикуй его и не сохраняй в репозитории. Задай в Orca signing secret и передай такое же значение через переменную окружения `PIPELINE_WEBHOOK_SECRET`.
4. Setup проверяет доступ к GitHub hooks, обновляет или создаёт webhook на `issues` с указанным URL, добавляет отсутствующие метки, подключает sweep и optimizer. Нужны права на webhooks и issues. При повторном запуске укажи тот же URL. Если адрес сменился, проверь старый webhook вручную. Чужие hooks не удаляются.
5. Подтверди [проверку цепочки](#проверка-цепочки) в терминале. Она создаёт временный issue и запускает роль.

При интерактивной установке мастер предложит подключить Orca. `--no-orca` пропускает настройку. При недоступном CLI, приложении или Cloud установка файлов завершается независимо от настройки бота. Исправь причину из диагностики и повтори `orca setup`. При неоднозначной привязке автоматизаций или другом репозитории в роутере настройка останавливается.

В режиме `--non-interactive` и при обновлении подключение запускается только с явным `--orca`. Требуются готовый бот и URL. Установщик принимает те же параметры проверки, что и setup.

```bash
bash install.sh --target ../my-project --non-interactive --orca \
  --bot my-project --webhook-url "$ORCA_WEBHOOK_URL" --test-chain
```

## Автоматизации

### `pipeline: router`

Webhook-автоматизация ловит `issues` с действиями `labeled` и `closed`. Фильтры:

```text
headers.x-github-event = issues
body.action in labeled,closed
```

`pick` передаёт в промпт `body.action`, `body.label.name`, `body.issue.number`, `body.issue.title` и `body.repository.full_name`. Роутер сначала выполняет детерминированные команды, не открывая LLM-сессию:

```text
state:approved -> bash OpenPipeline/pipeline merge --issue <N>
closed         -> bash OpenPipeline/pipeline epic-watch --issue <N>; bash OpenPipeline/pipeline sweep --apply
```

Если в `pipeline.config.json` задан `max_writers`, `orca setup` добавляет к `sweep --apply` и `sweep --check` флаг `--max-writers N`: после закрытия блокера следующий ребёнок стартует сразу, но число одновременных авторов не превышает лимит.

LLM-роль выбирается только для остальных меток (файлы `OpenPipeline/merge/role.md` и
`OpenPipeline/epic-watch/role.md` не существуют и не нужны):

```text
state:ready -> author; issue type Docs -> author-docs; issue type Visual -> author-visual
state:review -> reviewer
state:fix -> fixer
state:epic-final -> finalizer
state:rework -> planner
state:escalated -> escalator
```

Роутер не выполняет роль сам. Для роли с `"harness": "opencode"` в `models`
он запускает субагента OpenCode через инструмент `subagent` и ждёт отчёта;
модель берётся из `opencode.jsonc` (`agents.<role>.model`). Для роли с
`"harness": "codex"` он выполняет `codex exec --model <model> …` и ждёт
завершения команды — так можно использовать модель, доступную в Codex, а не в
OpenCode. В обоих случаях модели и harness задаются в `pipeline.config.json` →
`models`; подробности и пример — [opencode.md](opencode.md#модели-по-ролям).

Бот работает под аккаунтом человека. GitHub webhook добавляется через `gh api` на `issues`; повторный setup обновляет тот же hook, а не создаёт второй.

### `pipeline: optimizer`

При включённых `monitoring.trace` и `monitoring.optimizer` setup добавляет ежедневную проверку в 03:15 по часам планировщика. `OpenPipeline/pipeline optimize --check` разрешает запуск после накопления пакета. Для выбора модели используй `models.optimizer` или `models.default`. [Результат и управление мониторингом](../monitoring.md).

### `pipeline: sweep`

Webhook не переигрывает старые события. Пока Orca выключена, задачи в `state:*` ждут без запуска. Расписание догоняет текущее состояние:

```bash
orca automations create \
  --bot pipeline \
  --name "pipeline: sweep" \
  --trigger "*/5 * * * *" \
  --precheck "bash OpenPipeline/pipeline sweep --check" \
  --precheck-timeout 120 \
  --prompt "bash OpenPipeline/pipeline sweep --apply" \
  --runs-in new \
  --results-to none
```

`--check` возвращает 0 только когда есть задачи без claim. `--apply` переставляет `state:*` и запускает нужную роль через webhook. `--min-age` (5 минут) не даёт расписанию зациклиться на одной задаче. `--max-launch N` ограничивает пачку новых запусков за проход, `--max-writers N` (по умолчанию из `pipeline.config.json` → `max_writers`) не даёт превысить число одновременных `claim:author`.

Это schedule-автоматизация, а не webhook: она работает, даже если приложение было закрыто. Пропущенные запуски Orca выполняет по `missedRunPolicy`.

## Проверка цепочки

В интерактивном режиме setup предлагает создать тестовый issue. Enter подтверждает запуск, `n` пропускает. При `--no-input` тест выполняется только с явным `--test-chain` или `--test-issue N`. Флаг `--skip-test` отключает и вопрос, и тест.

- `--test-chain` создаёт временный issue и отдельным действием ставит `state:ready`, чтобы GitHub отправил событие `labeled`. Для этого заголовка роутер поручает author только взять задачу. Успех требует именно `claim:author`. После проверки команда снимает тестовые метки и закрывает созданный issue. Тайм-аут задаёт `--timeout` в секундах, по умолчанию 180.
- `--test-issue N` используй только для специально подготовленного открытого issue без состояния или в `state:triage`, без claim и `needs-human`. С обычным заголовком author может реально начать работу. После проверки команда восстанавливает исходное состояние, не закрывает issue и не удаляет прежние назначения.

Для протокола сохрани вывод установки с версией, именем бота, операциями над автоматизациями, номером webhook и строкой `claim:author`. Не прикладывай полные ответы CLI и GitHub с адресами и ключами.

## Ручной запуск

```bash
orca run --prompt "Ты author в OpenPipeline. issue: #12. Прочитай OpenPipeline/author/role.md и сделай переход."
```

`SOUL.md` бота может быть коротким: роль, проект, где читать правила. `MEMORY.md` Orca ведёт сам.
