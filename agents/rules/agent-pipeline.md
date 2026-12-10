# Пайплайн агента

Оркестрация работы. Детали ролей — в `agents/<роль>/role.md`; общие правила — `agents/rules/git.md`, `.github/ISSUE_TEMPLATE/agent-task.yml` и `task-authoring`. Этот файл задаёт только переходы, контекст и инварианты.

## Роль

Роль задаётся первым сообщением человека (`роль: <planner|dispatcher|author|reviewer|fixer>`) или выбором агента `<role>` из `opencode.jsonc`. Агент стартует с пустой сессией, читает `agents/<role>/role.md` и работает по нему. Механизм конкретной передачи — первое сообщение или выбранный агент, плюс context packet.

Сначала агент проверяет раздел «Вход» своего файла роли. Если данных не хватает — просит их и не начинает пайплайн. Если всё есть — начинает с первого шага.

## Поток

Шаг 0 — дорожная карта: `agents/roadmap.md` держит границу MVP, эпики по волнам и фронт работ. Если карты нет, `planner` сначала строит её (skill `roadmap`), иначе задачи появляются по одной и общей картины не видно. Статус эпиков в карте обновляет `make roadmap`.

| # | Роль | Вход | Выход | Дальше |
|---|------|------|-------|--------|
| 0 | `planner` | запрос человека | эпик + задачи с контрактом, native parent/blocked-by и метками | `dispatcher` |
| 1 | `dispatcher` | эпик (`kind:epic`) + его дети `state:ready` (Project — зеркало) | pipelines для детей эпика, `claim:dispatcher` | `author` |
| 2 | `author` | issue + context packet | PR, issue в `state:review` | `dispatcher` |
| 3 | `dispatcher` | PR и `state:review` | запуск ревью | `reviewer` |
| 4 | `reviewer` | issue + PR + base sha | `review: approve` или `review: changes` | `dispatcher` |
| 5 | `dispatcher` | вердикт | `fixer`, повторный `reviewer` или human handoff | `fixer` / `reviewer` / человек |
| 6 | `fixer` | PR + замечания | `fix: accepted/rejected`, обновлённый PR | `dispatcher` |
| 7 | `dispatcher` | `review: approve` + зелёный CI | squash-merge подзадачи в ветку эпика (или прямой `none` в `main`), `make task-done`, явное закрытие issue ребёнка | конец |
| 8 | человек | финальный PR эпика в `main`, `visual`-PR или `needs-human` с assignee | merge, закрытие эпика, `review: changes` или закрытие PR без merge | конец / `dispatcher` |
| 9 | `dispatcher` | отклонённый финальный PR + отзыв человека | план переделки в эпике, rework в том же PR: `fixer`/`reviewer` или `planner` → новые дети → тот же PR | человек |

Очередь — дети одного эпика в `state:ready` без `needs-human` (без claim, без открытых blocked-by). GitHub Project — отображение (`Ready`/`In Progress`/`Review`/`Todo`/`Done`), а не источник истины: его догоняет `make project-sync`.

## Эпики и приёмка

Эпик — issue с `kind:epic` и одним видимым результатом (`.github/ISSUE_TEMPLATE/epic.yml`). У него нет `Verify` и есть грубый `Scope` с `Size`: они нужны только карте (`make roadmap`), а не `PR guard` и не автору. На старте он получает ветку `epic/<N>-<slug>`, а в конце — один финальный PR в `main`. Эпик не получает `state:ready` и не попадает в очередь автора. Дети эпика — обычные задачи с native parent; они ветвятся от ветки эпика и PR-ят в неё.

`Visual proof` задачи начинается с одного из:

- `visual` — есть пруф (markdown для GitHub); PR уходит человеку;
- `none — <причина>` — показать нечего; PR может смержить `dispatcher`;
- `covered by epic #N` — визуальная приёмка на эпике; подзадачу мержит `dispatcher`.

Правила пруфа и запрет `none` на путях из `visual_proof_required_for` — `agents/shared/skills/visual-proof/SKILL.md`. После merge всех детей `dispatcher` открывает финальный PR ветки эпика в `main` с markdown-пруфом и передаёт человеку через `make pr-human` на этом PR. Человек смотрит пруф и мержит PR; merge закрывает эпик. Не принял — оставляет отзыв, и работа переделывается в том же PR (раздел «Отклонение эпика»).

Эпик — единица запуска `dispatcher`: он собирает детей через `make task-children N=<эпик>`, ведёт их до merge в ветку эпика или human handoff, затем открывает финальный PR эпика в `main` и передаёт человеку. Люди получают задачу через assignee (`make pr-human` для PR, `make task-human` для issue), а не через `@`-упоминание в комментарии.

Переходы делает только `dispatcher`. `reviewer` и `fixer` не вызывают друг друга. Если роли нужен человек, она сама делает `make task-human` (issue без PR) или `make pr-human` (есть PR) и возвращает управление; слот и `claim:dispatcher` освобождает `dispatcher`.

Человек запускает `planner` через `plan-change`, `dispatcher` — через `execute-tasks` с номером эпика; отклонённый эпик — командой `/rework <эпик>`. В rework `planner` вызывает `dispatcher`, а не человек. Одна сессия `dispatcher` ведёт один эпик; второй эпик — новая сессия.

## Отклонение эпика

Человек не принял финальный PR эпика. Это не повод закрывать PR или планировать всё заново: переделка идёт в той же ветке `epic/<N>-<slug>` и в том же PR, чтобы отзыв, diff и история остались в одном месте.

Действия человека — два:

1. Оставить отзыв в PR: GitHub-review с inline-тредами или один комментарий `review: changes <что не так>`.
2. Запустить `/rework <эпик>` — команда сразу открывает `dispatcher` в rework. Обычный запуск `dispatcher` на эпик тоже работает.

Метку `needs-human` и assignee снимает `human-resume.yml` сам по review или комментарию человека — вручную снимать не нужно. Если человек закрыл PR без merge, `dispatcher` переоткрывает его, а не создаёт новый.

Что делает `dispatcher`:

- Находит финальный PR эпика, включая закрытый, и читает отзыв, оставленный строго после последнего comment `human:` в этом PR (handoff): комментарии и inline-треды PR плюс комментарии эпика после того же времени. Служебные комментарии и бот пропускаются.
- До запуска ролей публикует план переделки комментарием в эпике: `rework: <UTC> — <отзыв одной строкой>` и `план: fixer | planner — <что именно>`. Это намерение, а не ожидание подтверждения: план не заменяет таблицу, переживает её пересборку, человек видит его до первого отчёта и может вмешаться ответом в PR.
- Правки в существующих файлах — `fixer` на финальном PR (issue = эпик, граница = пути из diff PR, новые пути запрещены), затем `reviewer`, затем `pr-human`.
- Новое направление или новые артефакты — `planner` в режиме rework: обновляет эпик и заводит недостающих детей с native parent и `state:ready`. Повторное подтверждение человека не нужно — его отказ и есть запрос. Дальше обычная очередь; дети PR-ят в ветку эпика, финальный PR обновляется сам.
- Отзыв непонятен или пуст — один вопрос через `pr-human`, без угадывания.
- Раундов `fixer`/`reviewer` внутри одного rework — не больше трёх; раунды отклонения человеком не ограничены.

## Dispatcher

Детали — skill `dispatch`. Инварианты:

- Один `dispatcher` ведёт ровно один эпик за сессию.
- Очередь — дети этого эпика в `state:ready` без `needs-human` и открытых blocked-by; `MAX_PARALLEL=0` снимает общий лимит, пересекающийся `Scope` не параллелится.
- Субагенты фоновые: `Task` возвращает `sessionID` сразу, отчёт приходит по одному. `dispatcher` не ждёт пачку: на каждый отчёт обновляет свою строку, освобождает слот и запускает следующую. `author`/`fixer` — не больше одного одновременно (общий рабочий каталог), `reviewer` может идти параллельно.
- Таблица эпика — комментарий к эпику (`make task-table`), единственный источник истины о том, кто где работает.
- Claim — метка `claim:<роль>`; TTL по `updatedAt` issue/PR: dispatcher 24 ч, остальные 12 ч. Протухший claim снимает `claims.yml` (`make claims APPLY=1`), не вручную.
- Ветка эпика `epic/<N>-<slug>` создаётся на старте от свежего `main`. Дети PR-ят в неё; GitHub игнорирует `Closes` вне default-ветки, поэтому после merge в ветку эпика `dispatcher` закрывает issue ребёнка явно.
- Merge — squash: подзадачи эпика в ветку эпика, прямые `none` в `main`. Прямые `visual`-задачи и финальный PR эпика мержит человек.
- Человек нужен — `make task-human` (вопрос без PR) или `make pr-human` (PR или финальный PR эпика) с человеческой причиной в `NOTE`; задача ждёт снятия `needs-human`.
- Раундов `reviewer ↔ fixer` не больше трёх.
- Все дети доведены — финальный PR эпика в `main` + `make pr-human N=<PR>`; эпик закрывает merge PR.
- Финальный PR отклонён — см. раздел «Отклонение эпика»: rework идёт в том же PR, новый эпик и новая ветка не нужны.

## Уведомления

 Агенты ходят под аккаунтом человека (`gh`), поэтому self-assign и self-mention уведомлений не создают. Уведомление даёт другой актор: workflow `.github/workflows/notify-human.yml` на метку `needs-human` комментирует от `github-actions[bot]` с `@<человек>`. Поэтому `make task-human` и `make pr-human` ставят `needs-human`; зависимость блокирует нативная связь blocked-by, и она никого не пингует.

Перед меткой команда пишет комментарий `human: <UTC> — <причина>`, и бот цитирует причину как есть: человек видит `@<человек>, <причина>`, а не шаблон. `NOTE` пишется обычными словами — что случилось и что нужно от человека. Запрос ревью бот не шлёт: PR создаётся под аккаунтом человека, а GitHub запрещает звать автора. Вопрос без PR (issue) — `make task-human`, готовый PR или финальный PR эпика — `make pr-human`. Проверка — `gh api "notifications?all=true"`: по проекту должен появиться `reason: mention`.

## Возврат человека

Человек отвечает в комментариях; если нужны правки — пишет `review: changes <...>`. Возврат будит один из сигналов: `/resume`/`task-resume`, снятие метки `needs-human`, **review человека в финальном PR эпика** (inline-треды или summary) или комментарий `review: changes`. Workflow `human-resume.yml` снимает метку и assignee с issue и связанного PR и возвращает `state:ready`/`state:review`; обычные ответы пайплайн не будят. Если PR эпика ещё помечен `needs-human`, но после последнего `human:` уже есть отзыв, `dispatcher` считает это возвратом и снимает метку сам. Как `dispatcher` это подхватывает — skill `dispatch`, раздел «Возврат человека».

## Ревью-цикл

Как проверять и оформлять — в скиллах: `reviewer` грузит skill `review` (поверх `pr-review`), `fixer` — skill `fix` (поверх `pr-fix`). Здесь только переходы:

- `reviewer` публикует вердикт `review: approve` или `review: changes`; раунды считает `task.py`.
- Замечания — одним GitHub-review (`pulls/{pr}/reviews`) с inline-тредами и коротким `body`; формат каждого — `**Проблема:** …` и `**Предлагаемое исправление:** …`. Своё PR GitHub не даёт `APPROVE`/`REQUEST_CHANGES` (агент ходит под автором), поэтому `event: COMMENT`, а вердикт для `task.py` — отдельный комментарий `review: …`. При отдельном reviewer-аккаунте — настоящие `APPROVE`/`REQUEST_CHANGES`.
- `fixer` отвечает `fix: accepted/rejected` в тредах, правит в `Scope`, помечает исправленные треды 👍; треды не закрывает.
- `reviewer` на повторном ревью закрывает исправленные треды и только потом ставит `review: approve`, иначе новый `review: changes`. Треды закрывает только `reviewer`.
- Раундов `review: changes` не больше трёх. Подтверждения из скиллов заменены вызовом роли из `dispatcher`.

## Контекст

Передавай пакет ссылок, а не пересказ:

```text
role: reviewer
issue: #12
pr: #34
base: <sha>
docs: docs/architecture.md §...
```

Агент сам читает issue, diff, документы и этот файл. Не передавай переписку других ролей и не пересказывай diff.

## Контракт issue

Поля и обязательность — в `.github/ISSUE_TEMPLATE/agent-task.yml`. Issue = контракт: `Goal`, `Context`, `Scope`, `Acceptance criteria`, `Visual proof`, `Verify`. Пустые или противоречащие поля — вопрос в issue, не код. `Scope` — ожидаемые пути: если diff вышел за них, `PR guard` не блокирует PR, пока автор объяснил причину в разделе `## Изменения Scope`. Issue менять не нужно.

Dropdown-поля формы не создают метки. Триаж запускает `make task-promote N=<N>`: Area/Size уходят в Project, задача получает `state:ready`; `needs-human` ставит человек.

## Захват и комментарии

Захват — метка `claim:<роль>`, а не комментарий. Метка видна в списке, не засоряет ленту и снимается автоматически по TTL. TTL считается по активности issue и открытого PR: `updatedAt`, без heartbeat.

```text
claim:dispatcher | claim:author | claim:reviewer | claim:fixer
```

TTL: dispatcher 24 ч, остальные 12 ч. Workflow `claims.yml` раз в час запускает `make claims APPLY=1`, снимает протухший claim и оставляет один комментарий `released: stale ...`.

Вердикты остаются комментариями:

```text
review: approve
review: changes <файл:строка> <серьёзность> <причина>
fix: accepted <...> / fix: rejected <...>
human: <UTC> — <причина обычными словами>
rework: <UTC> — <план переделки эпика>
```

`human:` читает `notify-human.yml` и цитирует причину человеку. `rework:` пишет `dispatcher` — это план, а не переход: при сборе отзыва после handoff его пропускай.

## Метки и состояния

- `state:triage` — новая, ещё не готова (нет метки = triage).
- `state:ready` — можно брать. Агенты берут любую такую задачу без claim.
- `claim:<роль>` — кто уже работает: `dispatcher` на эпике, `author`/`fixer`/`reviewer` на задаче. Кладётся поверх `state:ready`/`state:review`.
- `state:review` — PR открыт, ждёт ревью.
- `state:blocked` метки нет: блокировка — нативная связь blocked-by, закрытие блокера снимает её само.
- `needs-human` — задачу не отдают агенту: нужно решение человека. Не блокирует остальные задачи.
- `kind:epic` — эпик с видимым результатом над задачами; не в очереди автора.

Приёмка не кодируется меткой: режим задаёт первая строка `Visual proof` (`visual`, `none — …`, `covered by epic #N`).

Переходы: `triage → ready → review`; claim ставится и снимается поверх, цикл исправлений остаётся в `review`; закрытие — merge PR с `Closes #N` и `make task-done N=<N>` (Project → Done). Эпик закрывает человек после merge детей и прогона `Visual proof`.

## Финальное ревью

Готовый PR передаётся человеку одной командой:

```powershell
make pr-human N=<PR> NOTE="готово к ревью — <что смотреть>"
```

`pr-human` назначает человека assignee на PR, ставит `needs-human` и пишет причину; workflow `notify-human.yml` цитирует её человеку от бота — это и есть уведомление. Вопрос по issue без PR — `make task-human N=<N> NOTE="..."`. Ревьюером человека на PR поставить нельзя: агент создаёт PR под его же аккаунтом.

В PR пиши обычными словами, без анкеты: что сделано, как это увидеть или проверить, чему верить в `Visual proof`, что осталось открытым. Не дублируй критерии и `Verify` построчно — человек возьмёт их из PR.

Для `visual`-задач merge и закрытие issue — за человеком. Для `none` и подзадач эпика merge делает `dispatcher` (см. раздел Dispatcher), issue закрывается `make task-done`. Финальный PR эпика передаётся так же — `make pr-human` на PR; эпик закрывает его merge.

## Инварианты

- Diff остаётся в ожидаемом `Scope`; выход за него допускается, если автор записал причину и пути в `## Изменения Scope` PR. `Makefile`, `agents/task.py`, `agents/pr_guard.py`, `agents/common.py` и `.github/workflows/**` — защищённые, их правка требует `scope:override` (метку ставит человек с write-доступом).
- Перед PR проходят тесты, `Verify`; `Visual proof` воспроизводится либо `none` законен.
- Ревью идёт в чистой сессии; автор не ревьюит свой PR. Различить сессии по GitHub-логину нельзя (все агенты ходят одним `gh`), это процессный инвариант.
- `reviewer` не правит код, `fixer` не принимает замечания вслепую.
- Переходами владеет `dispatcher`; роли возвращают ему управление. Один `dispatcher` — один эпик.
- Параллельно не идут задачи с пересекающимся `Scope`.
- Секреты и новые внешние ассеты (`*.png`, архивы, бинари и т.п.) не коммитятся; `PR guard` блокирует их, кроме `scope:override` для ассетов.
- `author`, `reviewer` и `fixer` PR не мержат. `dispatcher` мержит только `none` и подзадачи эпика, squash, при зелёном CI и `review: approve`; `visual`-задачи и эпики закрывает человек.
- Diff под `none` не трогает пути из `visual_proof_required_for` (код и ассеты); иначе нужен `visual`.

## Стоп-условия

- Контракт или контекст неполный — вопрос в issue, не код.
- Свежий claim любого вида — не дублируй запуск; старше 2 часов — проверь и перехвати (`--force`).
- Задач в batch больше, чем заданный `MAX_PARALLEL` — остальные ждут, не превышай лимит; при `MAX_PARALLEL=0` лимита нет.
- Нужен файл вне `Scope` — добавь его и причину в `## Изменения Scope` PR, issue не правь; защищённые пути — человек.
- Нет ответа на блокирующий вопрос — `needs-human` и `make task-release N=<N>`.
- Три раунда ревью не сошлись — человек.
- Все задачи batch в `needs-human`/`blocked` — сообщи и остановись.
- Роль вернула неполный результат — не угадывай, остановись и позови человека.
- Отзыв человека по эпику пуст или противоречив — один вопрос через `pr-human`, не угадывай.
- Роли расходятся с этим файлом — остановиться и позвать человека.

## Definition of Done

- Issue ребёнка закрыт явно после merge в ветку эпика, либо merge PR с `Closes #N` в `main`.
- `review: approve` от независимой сессии и, для `visual`-задач и эпиков, ревью человека.
- `dispatcher` снял `claim:dispatcher` и довёл каждого ребёнка эпика до merge, human handoff или причины остановки.
- Таблица эпика (комментарий на эпике) заполнена: каждый ребёнок в `done`, `human` или `blocked`.
- Человек, которому передан PR или issue, стоит у него в assignee (`make pr-human` для PR, `make task-human` для issue).
- `Verify` и `Visual proof` есть в PR; режим (`visual`/`none`/`covered by epic`) соблюдён.
- Финальный PR эпика смержен человеком в `main` и закрыл эпик.
- Отклонённый финальный PR переделан в той же ветке и PR: отзыв разобран, исправления или новые дети внесены, PR снова передан человеку.
- Diff в ожидаемом `Scope` или выход объяснён в `## Изменения Scope`; защищённые пути не тронуты без `scope:override`.
- Нет секретов, новых внешних ассетов и временных файлов.
- `make task-done N=<N>` перевёл Project в `Done`.

## Для машин

`make task-ready JSON=1`, `make task-show N=12 JSON=1`, `make task-status JSON=1`, `make task-children N=10 JSON=1` — стабильный JSON для планировщика и `dispatcher`. `task-status` содержит `active`, `max_parallel` (`0` = без ограничения), `scope_overlaps`, `review_rounds`, `claim` каждого issue; `task-children` — открытые дети эпика по native parent. `make task-table N=10` строит таблицу эпика из детей (включая закрытых), меток, claim и открытых PR и обновляет комментарий, сохраняя `Заметки`; `BODY=path` — ручной оверрайд. `make task-note N=10 ISSUE=12 NOTE="..."` правит одну заметку. Обе команды принимают `JSON=1` и возвращают `number`, `created`/`issue`, `url`.

## Связанные файлы

- `AGENTS.md` — точка входа и ссылки.
- `opencode.jsonc` — агенты `planner`, `dispatcher`, `author`, `reviewer`, `fixer` (system из `agents/<роль>/role.md`) и команда `rework`.
- `agents/commands/` — команды человека: `rework` (отклонённый эпик).
- `agents/<роль>/` — `role.md` и скиллы этой роли; общие скиллы — в `agents/shared/skills/`.
- `agents/planner/skills/plan-change/SKILL.md` — человек → `planner`.
- `agents/dispatcher/skills/execute-tasks/SKILL.md` — эпик → `dispatcher`.
- `agents/dispatcher/skills/dispatch/SKILL.md` — как вести эпик и таблицу.
- `agents/author/skills/author/SKILL.md` — как выполнять issue до PR.
- `agents/reviewer/skills/review/SKILL.md` — как ревьюить PR проекта (использует `pr-review`).
- `agents/fixer/skills/fix/SKILL.md` — как фиксить замечания в PR проекта (использует `pr-fix`).
- `agents/shared/skills/pr-review/SKILL.md` и `agents/shared/skills/pr-fix/SKILL.md` (копии в репозитории) — diff, inline-треды, реакции и закрытие обсуждений.
- `agents/rules/git.md` — ветки, conventional commits, теги и релизы.
- `.github/ISSUE_TEMPLATE/agent-task.yml` — форма задачи.
- `.github/ISSUE_TEMPLATE/epic.yml` — форма эпика.
- `.github/pull_request_template.md` — шаблон PR.
- `.github/workflows/delete-branch.yml` — удаление head-ветки после merge.
- `.github/workflows/claims.yml` — часовой сброс протухших `claim:*` по активности issue/PR.
- [Makefile](../../Makefile) — команды задач и проверок.
- `agents/task.py` — claim, stale, deps, review, done, release, status.
- `agents/pr_guard.py` — проверка контракта, Scope, ассетов и секретов в PR.
- `agents/common.py` — общий парсер контракта для CLI и guard.
- `agents/check_docs.py` — проверка относительных ссылок в документации.
- `agents/planner/skills/task-authoring/SKILL.md` — контракт и публикация задач.
- `agents/shared/skills/visual-proof/SKILL.md` — что считается визуальной приёмкой.
- [agents/proof.py](../../agents/proof.py) — сборка markdown-пруфа.
