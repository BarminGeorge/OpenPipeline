# GitHub: заголовки, метки и Project

Правила настройки GitHub. Источник правды — файлы в репозитории: `.github/labels.json` для меток и `.github/project.json` для полей Project. Руками метки и поля не заводятся.

## Заголовки

| вид | заголовок | пример |
|---|---|---|
| эпик | `[EPIC] <видимый результат>` | `[EPIC] ui — тайлы и анимации` |
| задача | `<area>: <видимый результат>` | `ui: легенда слоёв` |
| баг | `bug: <что сломано>` | `bug: реки не доходят до устья` |

Префикс `[EPIC]` нужен, чтобы эпики находились глазами в общем списке. Метка `kind:epic` остаётся для машинных выборок.

## Метки

Список меток — `.github/labels.json`; всё остальное удаляется `make labels-sync`.

| метка | кто ставит | смысл |
|---|---|---|
| `state:triage` | форма / код | новая, ещё не готова |
| `state:ready` | `make task-promote` | можно брать агенту |
| `state:review` | `make task-stage` | PR открыт, нужен reviewer |
| `state:fix` | `make task-stage` | есть замечания, нужен fixer |
| `state:approved` | `make task-stage` | ревью пройдено, нужен merge |
| `state:epic-final` | `epic_watch.py` | все дети закрыты, нужен финальный PR |
| `state:rework` | человек / review-бот | финальный PR отклонён, нужен planner |
| `state:escalated` | `make task-stage` | три раунда не сошлись, нужен человек |
| `claim:author` | `make task-claim` | задачу пишет author |
| `claim:reviewer` | `make task-claim ROLE=reviewer` | задачу ревьюит reviewer |
| `claim:fixer` | `make task-claim ROLE=fixer` | правки делает fixer |
| `kind:epic` | форма эпика | эпик, в очередь автора не идёт |
| `needs-human` | человек | не отдавать агенту: нужно решение человека |
| `scope:override` | человек с write | разрешить защищённые пути пайплайна |

Правила:

- Агент берёт любую `state:ready` задачу. Отдельной метки «можно агенту» нет: исключение помечается `needs-human`.
- **Захват — метка `claim:<роль>`, без комментариев.** Задача сохраняет `state:ready`; claim показывает, кто именно на ней сидит. `make task-release` снимает claim.
- `Area`, `Size` и `Priority` — не метки. Это dropdown в issue и поля Project.
- `Priority` ставится только эпику. Порядок работы задаёт `agents/roadmap.md`, а не приоритет отдельной задачи.
- Метка вне `.github/labels.json` — ошибка: `make labels-check` падает, `make labels-sync` удаляет лишнее.

## Захват и TTL

Метка не хранит время, поэтому TTL считается по активности: `updatedAt` issue или открытого PR задачи.

| claim | TTL |
|---|---|
| `claim:author` | 12 ч |
| `claim:reviewer` | 12 ч |
| `claim:fixer` | 12 ч |

Workflow `claims.yml` раз в час запускает `make claims APPLY=1`: снимает протухший claim, возвращает `state:ready` и оставляет один комментарий `released: stale ...`. Это единственный комментарий в механике захвата.

Сердцебиения не нужны: коммиты и ревью в PR обновляют `updatedAt` PR, и claim не считается протухшим.

## Project

| поле | тип | кто заполняет |
|---|---|---|
| `Status` | select | код: `task-promote`, `claim`, `review`, `release`, `done` |
| `Size` | select S/M/L | `promote` / `project-sync` из тела issue |
| `Area` | select | `promote` / `project-sync` из тела issue |
| `Priority` | select P0–P3 | только эпики, из тела issue |
| `Agent` | select | `claim` |
| `Branch` | текст | `claim`, очищается при `release` |

Соответствие состояний и `Status`: `triage` → `Todo`, `ready` → `Ready` (или `In Progress` при активном claim), `review` → `Review`, закрытая задача → `Done`.

## Зависимости и подзадачи

Зависимости и принадлежность — нативные связи GitHub, а не поля тела и не метки.

- Блокер — связь «blocked by»: `gh issue edit <N> --add-blocked-by <блокеры>`. Её ставит `planner` или `make task-block BY=...`.
- Секции `Depends on` и чек-листа `Subtasks` в теле нет: GitHub показывает связи в карточке и в списках, код читает их оттуда же.
- Пока блокер открыт, задача не попадает в очередь и `task-claim` падает. Закрытие блокера разблокирует само.
- Подзадача эпика — native parent: `gh issue edit <N> --parent <эпик>`. `task-children` и roadmap читают `parent`.
- Отдельной метки `state:blocked` нет: GitHub показывает блокировку сам.

Project — отображение, а не источник истины: всё восстанавливается из issues.

## Команды

```powershell
make labels-check        # сравнить метки с .github/labels.json
make labels-sync         # создать/обновить нужные, удалить лишние
make project-sync        # dry-run: что попадёт в Project
make project-sync APPLY=1
make claims              # dry-run: протухшие claim:*
make claims APPLY=1
make roadmap             # блок статуса в agents/roadmap.md
```

## Настройка с нуля

1. `make labels-sync` — метки из `.github/labels.json`.
2. Создать Project и поля `Status`, `Priority`, `Size`, `Area`, `Agent`, `Branch`.
3. Записать `owner`, `repo`, `number`, `id` и id полей с опциями в `.github/project.json` (образец — `.github/project.json.example`):
   ```powershell
   gh project field-list <N> --owner <login> --format json
   ```
4. `make project-sync APPLY=1` — добавить открытые issues и выставить поля.
5. `make labels-check` и `make roadmap` — проверить.

Чего в Project нет намеренно: `Verify`, связи и прочие копии полей issue. Они дублируют тело задачи и устаревают; источник — issue.
