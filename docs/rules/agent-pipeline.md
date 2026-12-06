# Пайплайн агента

Оркестрация работы. Детали ролей — в `agents/roles/*.md`; общие правила — `docs/rules/git.md`, `.github/ISSUE_TEMPLATE/agent-task.yml` и `task-authoring`. Этот файл задаёт только переходы, контекст и инварианты.

## Роль

Роль задаётся первым сообщением человека (`роль: <orchestrator|dispatcher|author|reviewer|fixer>`) или выбором агента `.opencode/agent/<role>.md`. Агент стартует с пустой сессией, читает `agents/roles/<role>.md` и работает по нему. Механизм передачи — первое сообщение или выбранный агент, плюс context packet.

Сначала агент проверяет раздел «Вход» своего файла роли. Если данных не хватает — просит их и не начинает пайплайн. Если всё есть — начинает с первого шага.

## Поток

| # | Роль | Вход | Выход | Дальше |
|---|------|------|-------|--------|
| 0 | `orchestrator` | запрос человека | эпик + задачи с контрактом, `Depends on`, `Epic` и метками | `dispatcher` |
| 1 | `dispatcher` | эпик (`kind:epic`) + его дети `state:ready` + `agent-ok` (Project — зеркало) | pipelines для детей эпика, `dispatch:claim:` | `author` |
| 2 | `author` | issue + context packet | PR, issue в `state:review` | `dispatcher` |
| 3 | `dispatcher` | PR и `state:review` | запуск ревью | `reviewer` |
| 4 | `reviewer` | issue + PR + base sha | `review: approve` или `review: changes` | `dispatcher` |
| 5 | `dispatcher` | вердикт | `fixer`, повторный `reviewer` или human handoff | `fixer` / `reviewer` / человек |
| 6 | `fixer` | PR + замечания | `fix: accepted/rejected`, обновлённый PR | `dispatcher` |
| 7 | `dispatcher` | `review: approve` + зелёный CI | merge PR без визуальной приёмки, `make task-done` | конец |
| 8 | человек | `visual`-PR, `needs-human` с assignee или готовый эпик | merge, `make task-done`, закрытие эпика | конец |

Очередь — дети одного эпика с метками `state:ready` + `agent-ok` (без `state:claimed`, с закрытыми `Depends on`). GitHub Project — отображение (`Ready`/`In Progress`/`Review`/`Todo`/`Done`), а не источник истины: на Free-репо он наполняется вручную.

## Эпики и приёмка

Эпик — issue с `kind:epic` и одним видимым результатом (`.github/ISSUE_TEMPLATE/epic.yml`). У него нет `Scope`, ветки и PR; он не получает `agent-ok` и не попадает в очередь автора. Дети эпика — обычные задачи с заполненным полем `Epic`.

`Visual proof` задачи начинается с одного из:

- `visual` — есть HTML-пруф; PR уходит человеку;
- `none — <причина>` — показать нечего; PR может смержить `dispatcher`;
- `covered by epic #N` — визуальная приёмка на эпике; подзадачу мержит `dispatcher`.

Правила пруфа и запрет `none` на source/asset-путях — `.opencode/skills/visual-proof/SKILL.md` и `visual_proof_required_for` в `pipeline.config.json`. После merge всех детей человек прогоняет `Visual proof` эпика и закрывает эпик.

Эпик — единица запуска `dispatcher`: он собирает детей через `make task-children N=<эпик>`, ведёт их до merge или human handoff, затем передаёт эпик человеку. Люди получают задачу через assignee (`make task-human`), а не через `@`-упоминание в комментарии.

Переходы делает только `dispatcher`. `reviewer` и `fixer` не вызывают друг друга. Если роли нужен человек, она сама делает `make task-human` и возвращает управление; слот и `dispatch:claim` освобождает `dispatcher`.

Человек запускает `orchestrator` через `plan-change`, `dispatcher` — через `execute-tasks` с номером эпика.

## Dispatcher

- В начале сессии `dispatcher` создаёт таблицу всех детей эпика в `$env:TEMP\<temp_slug>\dispatch\<эпик>.md` (issue, Scope, `Depends on`, этап, агент, PR). Таблица — источник истины о том, кто где работает; строка с этапом не `queued` не запускается повторно.
- Собери batch из детей эпика с метками `state:ready` + `agent-ok`; явный список issue от человека переопределяет очередь, если относится к тому же эпику.
- Перед запуском: `make task-deps` (при необходимости `make task-deps APPLY=1`) — открытые `Depends on` переводятся в `state:blocked`.
- `MAX_PARALLEL` (по умолчанию `0` — без ограничения) — необязательный верхний предел; параллельность ограничена только пересечением `Scope`. `make task-status` показывает `active/max_parallel`, `scope_overlaps` и `review_rounds`.
- Задачи с пересекающимся `Scope` не запускаются параллельно (`scope_overlaps` в `task-status --json`). Все остальные `queued` дети эпика запускаются сразу.
- `dispatch:claim: <agent> at <UTC>; role: author; issue: #N` на каждый issue, TTL 2 часа. Формат распознаётся `agents/task.py`.
- После каждого возврата роли `dispatcher` обновляет строку таблицы и сразу берёт следующую `queued`.
- Каждый PR и цикл ревью ведутся независимо. После `review: approve` `dispatcher` классифицирует PR:
  - `Epic` заполнен или `Visual proof` — `none` → squash merge и `make task-done`;
  - `Visual proof` — `visual` → human handoff (`make pr-human` + `make task-human`);
  - закрывает эпик (`Closes #N` на `kind:epic`) — только человек.
- Merge условия: `review: approve` в комментариях, зелёный обязательный CI, ветка обновлена от `origin/<default_branch>`, нет `needs-human` и `scope:override` без проверки. Merge — `gh pr merge <PR> --squash --delete-branch`, затем комментарий `merge: <agent> at <UTC>; pr: #<PR>`.
- `dispatcher` не мержит при красном CI, конфликте, устаревшей ветке или открытых вопросах; переводит в `needs-human` и продолжает batch.
- Человек нужен — роль делает `make task-human N=<N> NOTE="..."`; задача получает assignee-человека, роль возвращает управление `dispatcher`, а `dispatcher` снимает `dispatch:claim`, обновляет таблицу и продолжает batch.
- Задача с `needs-human` ждёт `make task-resume N=<N>`; после этого снова попадает в `state:ready` или `state:review`.
- Цикл `reviewer ↔ fixer` — не больше двух раундов на задачу; раунды считаются по `review: changes` и видны в `task-status`.
- Все дети эпика доведены — `make task-human N=<эпик> NOTE="..."`; `dispatcher` не закрывает эпик, это делает человек.

## Контекст

Передавай пакет ссылок, а не пересказ:

```text
role: reviewer
issue: #12
pr: #34
base: <sha>
docs: docs/rules/agent-pipeline.md §...
```

Агент сам читает issue, diff, документы и этот файл. Не передавай переписку других ролей и не пересказывай diff.

## Контракт issue

Поля и обязательность — в `.github/ISSUE_TEMPLATE/agent-task.yml`. Issue = контракт: `Goal`, `Context`, `Scope`, `Acceptance criteria`, `Visual proof`, `Verify`. Пустые или противоречащие поля — вопрос в issue, не код. `Scope` — единственные пути, которые можно менять.

Dropdown-поля формы не создают метки. Триаж запускает `make task-promote N=<N>`: Area/Size/Priority/Autonomy переносятся в метки, задача получает `state:ready` + `agent-ok` (или `needs-human`).

## Протокол комментариев

Состояния переходов и вердикты — комментарии с фиксированными префиксами. Их пишут `agents/task.py` и роли, читает `task.py` (claim TTL, вердикты, раунды).

```text
claim: <agent> at <UTC>; branch: <branch>
dispatch:claim: / review:claim: / fix:claim: <agent> at <UTC>
heartbeat: <UTC> — <note>
release: <UTC>
review: approve
review: changes <файл:строка> <серьёзность> <причина>
fix: accepted <...> / fix: rejected <...>
merge: <agent> at <UTC>; pr: #<PR>
```

`review: claim` не считается вердиктом; `release:` закрывает claim.

## Метки и состояния

- `state:triage` — новая, ещё не готова (нет метки = triage).
- `state:ready` — можно брать. Брать только вместе с `agent-ok`.
- `state:claimed` — уже в работе. Один issue = один агент.
- `state:review` — PR открыт.
- `state:blocked` — ждёт зависимость из `Depends on`.
- `needs-human` — ждёт ответа человека; не блокирует остальные задачи.
- `kind:epic` — эпик с видимым результатом над задачами; не получает `agent-ok`, не в очереди автора.

Приёмка не кодируется меткой: режим задаёт первая строка `Visual proof` (`visual`, `none — …`, `covered by epic #N`).

Переходы: `triage → ready → claimed → review`; цикл исправлений остаётся в `review`; закрытие — merge PR с `Closes #N` и `make task-done N=<N>` (Project → Done). Эпик закрывает человек после merge детей и прогона `Visual proof`.

## Финальное ревью

После `review: approve`:

```powershell
make pr-human N=<N>
make task-human N=<N> NOTE="готово к ревью"
```

`pr-human` назначает человека assignee на PR, `task-human` — на issue; оба шлют уведомление на почту. И комментарий:

```text
Готово к человеческому ревью.
Сделано: ...
Как проверить: ...
Visual proof: <путь и что видно>
Verify: <вывод>
Открытые вопросы: ...
```

Для `visual`-задач merge и закрытие issue — за человеком. Для `none` и подзадач эпика merge делает `dispatcher` (см. раздел Dispatcher), issue закрывается `make task-done`. Готовый эпик тоже передаётся через `make task-human N=<эпик>` и закрывается человеком.

## Инварианты

- Меняются только пути из `Scope`; защищённые файлы из `protected_paths`/`protected_prefixes` в `pipeline.config.json` требуют `scope:override` (метку ставит человек с write-доступом).
- Перед PR проходят тесты, `Verify`; `Visual proof` воспроизводится либо `none` законен.
- Ревью идёт в чистой сессии; автор не ревьюит свой PR. Различить сессии по GitHub-логину нельзя (все агенты ходят одним `gh`), это процессный инвариант.
- `reviewer` не правит код, `fixer` не принимает замечания вслепую.
- Переходами владеет `dispatcher`; роли возвращают ему управление.
- Параллельно не идут задачи с пересекающимся `Scope`.
- Секреты и новые внешние ассеты (`*.png`, архивы, бинари и т.п.) не коммитятся; `PR guard` блокирует их, кроме `scope:override` для ассетов.
- `author`, `reviewer` и `fixer` PR не мержат. `dispatcher` мержит только `none` и подзадачи эпика, squash, при зелёном CI и `review: approve`; `visual`-задачи и эпики закрывает человек.
- Diff под `none` не трогает `visual_proof_required_for`; иначе нужен `visual`.

## Стоп-условия

- Контракт или контекст неполный — вопрос в issue, не код.
- Свежий claim любого вида — не дублируй запуск; старше 2 часов — проверь и перехвати (`--force`).
- Задач в batch больше, чем заданный `MAX_PARALLEL` — остальные ждут, не превышай лимит; при `MAX_PARALLEL=0` лимита нет.
- Нужен выход за `Scope` — комментарий и ожидание; защищённые пути — человек.
- Нет ответа на блокирующий вопрос — `needs-human` и `make task-release N=<N>`.
- Два раунда ревью не сошлись — человек.
- Все задачи batch в `needs-human`/`blocked` — сообщи и остановись.
- Роль вернула неполный результат — не угадывай, остановись и позови человека.
- Роли расходятся с этим файлом — остановиться и позвать человека.

## Definition of Done

- Issue закрыт через merge PR с `Closes #N`.
- `review: approve` от независимой сессии и, для `visual`-задач и эпиков, ревью человека.
- `dispatcher` снял `dispatch:claim` и довёл каждого ребёнка эпика до merge, human handoff или причины остановки.
- Таблица эпика (`$env:TEMP\<temp_slug>\dispatch\<эпик>.md`) заполнена: каждый ребёнок в `done`, `human` или `blocked`.
- Человек, которому передан PR или эпик, стоит у него в assignee (`make task-human`).
- `Verify` и `Visual proof` есть в PR; режим (`visual`/`none`/`covered by epic`) соблюдён.
- Эпик закрыт человеком после merge всех детей и прогона `Visual proof` эпика.
- Diff не выходит за `Scope`; защищённые пути не тронуты без `scope:override`.
- Нет секретов, новых внешних ассетов и временных файлов.
- `make task-done N=<N>` перевёл Project в `Done`.

## Для машин

`make task-ready JSON=1`, `make task-show N=12 JSON=1`, `make task-status JSON=1`, `make task-children N=10 JSON=1` — стабильный JSON для планировщика и `dispatcher`. `task-status` содержит `active`, `max_parallel` (`0` = без ограничения), `scope_overlaps`, `review_rounds`, `claim` каждого issue; `task-children` — открытые дети эпика с полем `Epic`.

## Связанные файлы

- `AGENTS.md` — точка входа и ссылки.
- `.opencode/agent/` — агенты-обёртки ролей.
- `agents/roles/` — пайплайны ролей; агент читает свой файл.
- `pipeline.config.json` — проект, человек, ветка, зоны, защищённые пути.
- `.opencode/skills/plan-change/SKILL.md` — человек → `orchestrator`.
- `.opencode/skills/execute-tasks/SKILL.md` — эпик → `dispatcher`.
- `.opencode/skills/task-authoring/SKILL.md` — контракт и публикация задач.
- `.opencode/skills/visual-proof/SKILL.md` — что считается визуальной приёмкой.
- `docs/rules/git.md` — ветки, conventional commits, теги и релизы.
- `.github/ISSUE_TEMPLATE/agent-task.yml` — форма задачи.
- `.github/ISSUE_TEMPLATE/epic.yml` — форма эпика.
- `.github/pull_request_template.md` — шаблон PR.
- `.github/workflows/pr-guard.yml` — PR guard в CI.
- `Makefile` — команды задач и проверок.
- `agents/task.py` — claim, heartbeat, deps, review, done, release, status, children.
- `agents/pr_guard.py` — проверка контракта, Scope, ассетов и секретов в PR.
- `agents/config.py` — загрузка `pipeline.config.json`.
- `agents/common.py` — общий парсер контракта для CLI и guard.
- `agents/check_docs.py` — проверка относительных ссылок в документации.
- `tools/proof.py` — сборка HTML-пруфа.
