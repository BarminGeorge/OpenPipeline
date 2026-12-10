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

Список меток — `.github/labels.json`; всё остальное удаляется `python agents/labels.py --apply`.

| метка | кто ставит | смысл |
|---|---|---|
| `state:triage` | форма / код | новая, ещё не готова |
| `state:ready` | `agents/task.py promote` | можно брать агенту |
| `state:review` | `agents/task.py stage` | PR открыт, нужен reviewer |
| `state:fix` | `agents/task.py stage` | есть замечания, нужен fixer |
| `state:approved` | `agents/task.py stage` | ревью пройдено, нужен merge |
| `state:epic-final` | `epic_watch.py` | все дети закрыты, нужен финальный PR |
| `state:rework` | человек / review-бот | финальный PR отклонён, нужен planner |
| `state:escalated` | `agents/task.py stage` | три раунда не сошлись, нужен человек |
| `claim:author` | `agents/task.py claim` | задачу пишет author |
| `claim:reviewer` | `agents/task.py claim --role reviewer` | задачу ревьюит reviewer |
| `claim:fixer` | `agents/task.py claim --role fixer` | правки делает fixer |
| `kind:epic` | форма эпика | эпик, в очередь автора не идёт |
| `needs-human` | человек | не отдавать агенту: нужно решение человека |
| `scope:override` | человек с write | разрешить защищённые пути пайплайна |

Правила:

- Агент берёт любую `state:ready` задачу. Отдельной метки «можно агенту» нет: исключение помечается `needs-human`.
- **Захват — метка `claim:<роль>`, без комментариев.** Задача сохраняет `state:ready`; claim показывает, кто именно на ней сидит. `python agents/task.py release <N>` снимает claim.
- `Area`, `Size` и `Priority` — не метки. Это dropdown в issue и поля Project.
- `Priority` ставится только эпику. Порядок работы задаёт Project (поле `Wave`), а не приоритет отдельной задачи.
- Метка вне `.github/labels.json` — ошибка: `python agents/labels.py --check` падает, `python agents/labels.py --apply` удаляет лишнее.

## Захват и TTL

Метка не хранит время, поэтому TTL считается по активности: `updatedAt` issue или открытого PR задачи.

| claim | TTL |
|---|---|
| `claim:author` | 12 ч |
| `claim:reviewer` | 12 ч |
| `claim:fixer` | 12 ч |

Workflow `claims.yml` раз в час запускает `python agents/task.py stale --apply`: снимает протухший claim, возвращает `state:ready` и оставляет один комментарий `released: stale ...`. Это единственный комментарий в механике захвата.

Сердцебиения не нужны: коммиты и ревью в PR обновляют `updatedAt` PR, и claim не считается протухшим.

## Project

| поле | тип | кто заполняет |
|---|---|---|
| `Status` | select | код: `promote`, `claim`, `stage`, `release`, `done` |
| `Size` | select S/M/L | `promote` / `project-sync` из тела issue |
| `Area` | select | `promote` / `project-sync` из тела issue |
| `Priority` | select P0–P3 | только эпики, из тела issue |
| `Wave` | number | `roadmap.py --sync`: волна из native blocked-by |
| `Agent` | select | `claim` |
| `Branch` | текст | `claim`, очищается при `release` |

Соответствие состояний и `Status`: `triage` → `Todo`, `ready` → `Ready` (или `In Progress` при активном claim), `review` → `Review`, закрытая задача → `Done`.

## Зависимости и подзадачи

Зависимости и принадлежность — нативные связи GitHub, а не поля тела и не метки.

- Блокер — связь «blocked by»: `gh issue edit <N> --add-blocked-by <блокеры>`. Её ставит `planner` или `python agents/task.py block <N> --by ...`.
- Секции `Depends on` и чек-листа `Subtasks` в теле нет: GitHub показывает связи в карточке и в списках, код читает их оттуда же.
- Пока блокер открыт, задача не попадает в очередь и `claim` падает. Закрытие блокера разблокирует само.
- Подзадача эпика — native parent: `gh issue edit <N> --parent <эпик>`. `task-children` и roadmap читают `parent`.
- Отдельной метки `state:blocked` нет: GitHub показывает блокировку сам.

Project — отображение задач и карта проекта. Состав эпиков, `Scope`, `Size`, `Priority` и blocked-by восстанавливаются из issues; `Wave` пересчитывает `roadmap.py --sync`; текст плана (граница MVP, риски, post-MVP) — README Project, а граница MVP ещё и milestone `MVP`.

## Команды

```powershell
python agents/labels.py --check        # сравнить метки с .github/labels.json
python agents/labels.py --apply        # создать/обновить нужные, удалить лишние
python agents/task.py project-sync     # dry-run: что попадёт в Project
python agents/task.py project-sync --apply
python agents/task.py stale            # dry-run: протухшие claim:*
python agents/task.py stale --apply
python agents/roadmap.py               # текущая карта из issues
python agents/roadmap.py --sync        # добавить эпики и выставить Wave/Size/Area/Priority
python agents/roadmap.py --check       # открытые эпики на месте в Project
```

## Настройка с нуля

1. `python agents/labels.py --apply` — метки из `.github/labels.json`.
2. Создать Project и поля `Status`, `Priority`, `Size`, `Area`, `Wave`, `Agent`, `Branch`; milestone `MVP`.
   ```powershell
   gh project field-create <N> --owner <login> --name Wave --data-type NUMBER
   gh api repos/{owner}/{repo}/milestones -f title=MVP   # если milestone ещё нет
   ```
3. Записать `owner`, `repo`, `number`, `id` и id полей с опциями в `.github/project.json` (образец — `.github/project.json.example`):
   ```powershell
   gh project field-list <N> --owner <login> --format json
   ```
4. `python agents/task.py project-sync --apply` — добавить открытые issues и выставить поля.
5. `python agents/roadmap.py --sync` — добавить эпики и выставить поля; затем `python agents/labels.py --check` и `python agents/roadmap.py --check` — проверить.

Чего в Project нет намеренно: `Verify`, связи и прочие копии полей issue. Они дублируют тело задачи и устаревают; источник — issue.
