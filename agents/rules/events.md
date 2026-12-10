# События и метки

Оркестрация идёт через GitHub: метки — состояние, события — триггеры. Отдельного процесса, который раздаёт работу, нет.

## Состояния

| метка | смысл | кто ставит |
|---|---|---|
| `state:triage` | новая, нужен триаж | форма issue |
| `state:ready` | можно брать author | `agents/pipeline promote` / `agents/pipeline stage` |
| `state:review` | PR открыт, нужен reviewer | author / fixer |
| `state:fix` | есть замечания, нужен fixer | reviewer |
| `state:approved` | ревью пройдено, нужен merge | reviewer |
| `state:epic-final` | все дети закрыты, нужен финальный PR | epic-watch |
| `state:rework` | финальный PR отклонён, нужен planner | человек / review-бот |
| `state:escalated` | три раунда не сошлись, нужен человек | reviewer |
| `needs-human` | человек должен решить | роли и человек |

Claim — отдельная метка поверх состояния: `claim:author`, `claim:reviewer`, `claim:fixer`. Она защищает от параллельного запуска и снимается на выходе.

## Переходы

```text
triage --promote--> ready
ready --author--> review
ready --author visual--> direction draft (needs-human)
direction draft --человек ok/changes--> ready
review --reviewer approve--> approved
review --reviewer changes--> fix
fix --fixer--> review
approved --merge bot--> closed
review --3-й changes--> escalated + needs-human
all children closed --epic-watch--> epic-final
epic-final --finalizer--> needs-human
needs-human --человек отклонил--> rework
rework --planner--> epic-final
```

Переход делает роль командой:

```bash
agents/pipeline stage <N> review
agents/pipeline stage <N> fix
agents/pipeline stage <N> approved
agents/pipeline stage <N> escalated
agents/pipeline stage <эпик> rework
```

`stage` снимает старые `state:*` и `claim:*`, ставит новую метку и обновляет Project. В разделе «Критерии выхода» каждой роли эта команда обязательна.

## Триггеры

| событие | запускает | что делает |
|---|---|---|
| `state:ready` | author | claim, код, PR, `state:review` |
| `state:review` | reviewer | ревью, `state:approved` или `state:fix` |
| `state:fix` | fixer | исправления, `state:review` |
| `state:approved` | merge bot | `agents/pipeline merge --issue <N>` |
| `state:epic-final` | finalizer | финальный PR и пруф, `needs-human` |
| `state:rework` | planner | разбор отзыва и новые дети |
| `state:escalated` | escalator | объяснение человеку, `needs-human` |
| issue closed | epic-watch | `agents/pipeline epic-watch --issue <N>` |
| `needs-human` | notifier | уведомление человеку |

Настройка триггеров — в harness: Orca Bots, GitHub Actions или свой watcher. Примеры — `agents/harness/`.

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

Reviewer считает раунды `review: changes` по `task-show`/`verdict_state`. На третьем вместо `state:fix` ставит:

```bash
agents/pipeline stage <N> escalated --note "три раунда не сошлись"
```

`stage escalated` требует три раунда (или `--force`) и добавляет `needs-human`. Escalator объясняет человеку, что осталось.

### Направление

`Visual`-задача идёт циклом: автор публикует `direction: draft` с черновиком и зовёт человека, человек отвечает `direction: ok` или `direction: changes`. Комментарий человека с этими сигналами `human-resume` считает возвратом: снимает `needs-human` и ставит `state:ready`. Отдельного `state:*` нет. Раундов сколько нужно, лимита нет — это не `review: changes`. `direction: ok` нужен для `agents/pipeline stage <N> review`; без него переход падает.

### Финальный PR эпика

`agents/pipeline epic-watch` срабатывает на закрытие ребёнка:

1. находит родительский эпик;
2. проверяет, что все дети закрыты;
3. проверяет, что финального PR ещё нет;
4. ставит `state:epic-final`.

Finalizer собирает PR и пруф, передаёт человеку и снимает `state:epic-final`. Повторный запуск обновляет существующий PR, второй не создаёт.

Если человек отклонил финальный PR, он ставит `state:rework` на эпик (или это делает review-бот). Planner разбирает отзыв, заводит детей и возвращает эпик в `state:epic-final`.

### Merge bot

`agents/pipeline merge` мержит только `state:approved` + `MERGEABLE` + зелёные проверки. Не мержит:

- финальный PR эпика;
- `visual`-задачу;
- PR с `needs-human`, конфликтом или красными проверками.

`visual` и финальный PR уходят человеку через `agents/pipeline pr-human`.

### Ошибки

Если роль упала — `needs-human` с причиной или `state:failed` (если хочешь отдельную метку). Claim снимается вручную или workflow `claims.yml` по TTL 12 ч.
