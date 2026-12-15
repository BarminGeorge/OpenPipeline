# События и метки

Оркестрация идёт через GitHub: метки — состояние, события — триггеры. Отдельного процесса, который раздаёт работу, нет.

<!-- pipeline:rules:start -->
## Состояния

| метка | смысл | кто ставит |
|---|---|---|
| `state:triage` | новая, нужен триаж | форма issue |
| `state:ready` | можно брать author | `agents/pipeline promote` / `agents/pipeline stage` |
| `state:review` | PR открыт, нужен reviewer | author / fixer |
| `state:fix` | есть замечания или конфликт merge, нужен fixer | reviewer / merge bot |
| `state:approved` | ревью пройдено, нужен merge | reviewer |
| `state:epic-final` | все дети закрыты, нужен финальный PR | epic-watch |
| `state:rework` | финальный PR отклонён, нужен planner | человек / review-бот |
| `state:escalated` | три раунда не сошлись, нужен escalator | reviewer |
| `needs-human` | человек должен решить | escalator, роли и человек |

## Переходы

```text
state:triage --promote--> state:ready
state:ready --author--> state:review
state:ready --author visual--> direction draft
direction draft --человек ok/changes--> state:ready
state:review --reviewer approve--> state:approved
state:review --reviewer changes--> state:fix
state:fix --fixer--> state:review
state:approved --merge bot--> closed
state:approved --merge bot conflict--> state:fix
state:review --third changes--> state:escalated
state:escalated --escalator--> needs-human
all children closed --epic-watch--> state:epic-final
state:epic-final --finalizer--> needs-human
needs-human --человек отклонил--> state:rework
state:rework --planner--> ожидание детей
```

## Триггеры

| событие | запускает | что делает |
|---|---|---|
| state:ready | author | claim, код, PR, `state:review` |
| state:review | reviewer | ревью, `state:approved` или `state:fix` |
| state:fix | fixer | исправления или rebase при конфликте merge, `state:review` |
| state:approved | merge bot | `agents/pipeline merge --issue <N>` |
| state:epic-final | finalizer | финальный PR и пруф, `needs-human` |
| state:rework | planner | разбор отзыва и новые дети |
| state:escalated | escalator | объяснение человеку, `needs-human` |
| issue closed | epic-watch → sweep | `epic-watch --issue <N>`, затем `sweep --apply`: следующий ребёнок стартует сразу |
| needs-human | notifier | уведомление человеку |
| расписание `*/5` | sweep | перезапуск текущих `state:*` без claim |
<!-- pipeline:rules:end -->

Claim — отдельная метка поверх состояния: `claim:author`, `claim:reviewer`, `claim:fixer`. Она защищает от параллельного запуска и снимается на выходе.

Переход делает роль командой:

```bash
agents/pipeline stage <N> review
agents/pipeline stage <N> fix
agents/pipeline stage <N> approved
agents/pipeline stage <N> escalated
agents/pipeline stage <эпик> rework
```

`stage` снимает старые `state:*` и `claim:*`, ставит новую метку и обновляет Project. В разделе «Критерии выхода» каждой роли эта команда обязательна.

## Sweep после простоя

Webhook и `github.labeled` видят только новое событие. Пока Orca выключена, события по уже стоящим `state:*` не приходят. `agents/pipeline sweep` догоняет текущее состояние GitHub.

- `agents/pipeline sweep` — dry-run: перечисляет задачи в `state:ready`, `state:review`, `state:fix`, `state:approved`, `state:epic-final`, `state:rework` и `state:escalated` без claim.
- `agents/pipeline sweep --check` — молчит и возвращает 0, если работа есть, и 1, если её нет. Команда подходит для precheck расписания.
- `agents/pipeline sweep --apply` — снимает и заново ставит `state:*`. Harness получает событие `labeled` и запускает роль.
- `agents/pipeline sweep --json` — список задач с номером, состоянием, ролью, действием и причиной пропуска.
- `--min-age <минуты>` (по умолчанию 5) пропускает задачи со свежим `updatedAt`. Это защищает от петли: после `--apply` метка обновляет issue, и следующий проход ждёт.
- `--max-launch <N>` — не запускать больше N задач за один проход (по умолчанию 0 — без лимита). Лишние кандидаты получают причину `max-launch`.
- `--max-writers <N>` — не запускать новых `author`, если уже работают N задач с `claim:author` (по умолчанию берётся `max_writers` из `pipeline.config.json`, 0 — без лимита). Лишние кандидаты получают причину `max-writers`; reviewer, fixer и merge не тормозятся.

Sweep пропускает `needs-human`, задачи с claim, задачи, чей PR уже помечен `needs-human` (иначе merge каждые 5 минут заново зовёт человека), и `state:ready` с открытыми blocked-by. Эпики не идут в очередь, кроме `state:epic-final` и `state:rework`.

Эпик, у которого все дети закрыты и нет открытого финального PR, получает `agents/pipeline epic-watch --epic <N>`. `epic-watch` сам проверяет состояние и не ставит второй `state:epic-final`.

В Orca sweep запускается расписанием каждые 5 минут: precheck `bash agents/pipeline sweep --check`, промпт `bash agents/pipeline sweep --apply`; при заданном `max_writers` setup добавляет `--max-writers N`. Закрытие задачи в router сразу запускает `epic-watch` и `sweep --apply`, поэтому следующий ребёнок не ждёт пятиминутное расписание. Расписание переживает выключение Orca: при следующем запуске оно видит текущее состояние. Настройка — `agents/harness/orca.md`.

## Обязательные правила

### Идемпотентность

Перед работой проверь:

- задача ещё в ожидаемом состоянии;
- `claim:<роль>` ещё нет;
- для `state:epic-final` нет открытого финального PR;
- для `state:escalated` нет уже опубликованного объяснения.

Повторный запуск должен либо сделать работу, либо выйти без изменений.

### Concurrency

На каждый issue/PR — своя группа параллелизма. Второй запуск по тому же номеру ждёт или выходит.

Глобальный WIP настраивается в триггерах: `max_writers`, `max_reviewers`, `max_epics`. Если платформа не умеет глобальный лимит, используй `concurrency` на уровне workflow или слот-метки.

### GitHub token

Метки, поставленные через `GITHUB_TOKEN`, не запускают новые workflow. Для цепочки «метка → следующий бот» нужен PAT/GitHub App или бот, который ходит под аккаунтом человека. Иначе переходы надо делать в одном job.

### Три раунда

Reviewer считает раунды `review: changes` по заголовкам GitHub-review связанного PR (`agents/pipeline show <N> --json` → `verdict.rounds`); старые `review: changes`-комментарии читаются только как fallback. На третьем вместо `state:fix` ставит:

```bash
agents/pipeline stage <N> escalated --note "три раунда не сошлись"
```

`stage escalated` требует три раунда (или `--force`) и ставит `state:escalated`. `needs-human` появляется только после того, как escalator объяснил человеку, что осталось. Если событие `state:escalated` потерялось (Orca была выключена), sweep перезапустит escalator — задача не останется без объяснения.

### Направление

`Visual`-задача идёт циклом: автор публикует `direction: draft` с черновиком и зовёт человека, человек отвечает `direction: ok` или `direction: changes`. Комментарий человека с этими сигналами `human-resume` считает возвратом: снимает `needs-human` и ставит `state:ready`. Отдельного `state:*` нет. Раундов сколько нужно, лимита нет — это не `review: changes`. `direction: ok` нужен для `agents/pipeline stage <N> review`; без него переход падает.

### Финальный PR эпика

`agents/pipeline epic-watch` срабатывает на закрытие ребёнка:

1. находит родительский эпик;
2. проверяет, что все дети закрыты;
3. проверяет, что финального PR ещё нет;
4. ставит `state:epic-final`.

Finalizer собирает PR и пруф, передаёт человеку и снимает `state:epic-final`. Повторный запуск обновляет существующий PR, второй не создаёт.

Если человек отклонил финальный PR, он ставит `state:rework` на эпик (или это делает review-бот). Planner разбирает отзыв и заводит детей, затем снимает `state:rework`; `state:epic-final` поставит `epic-watch`, когда новые дети закроются.

### Merge bot

`agents/pipeline merge` мержит только `state:approved` + `MERGEABLE` + зелёные проверки. Не мержит:

- финальный PR эпика;
- `visual`-задачу;
- PR с `needs-human` или красными проверками.

`visual` и финальный PR уходят человеку через `agents/pipeline pr-human`.

PR в `state:approved` с `CONFLICTING` merge bot переводит в `state:fix` с заметкой о конфликте: fixer перебазирует ветку на базовую, разрешает конфликт в `Scope`, прогоняет `Verify` и возвращает `state:review`. Конфликт вне `Scope` — `pr-human`. `UNKNOWN` ждёт следующего запуска merge.

### Ошибки

Если роль не может завершить переход — `agents/pipeline fail <N> --note "<причина>"`: снимает claim, ставит `needs-human` и пишет причину. Не оставляй claim: иначе задача висит до TTL 12 ч, а `claims.yml` снимет его только после простоя. `state:failed` как отдельная метка не нужна.
