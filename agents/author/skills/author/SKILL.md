---
name: author
description: "Выполняет задачу из GitHub Issue до PR: читает контракт, задаёт блокирующие вопросы, пишет тесты и код в `Scope`, прогоняет `Verify` и собирает `Visual proof`. Используй, когда задача в `state:ready` и нужен PR; роль author ведёт переход `ready → review`. Не используй, когда нужен ревью, правка после review или планирование: это `review`, `fix`, `plan-epic`."
---

# Автор

Контракт issue — [agent-task.yml](../../../../.github/ISSUE_TEMPLATE/agent-task.yml); PR и коммиты — `agents/rules/git.md`; пруф — skill `visual-proof`.

## Claim

`agents/pipeline claim <N> --agent <agent> --role author` (метка `claim:author`); ветка — `<N>/<slug>`. Снять: `agents/pipeline release <N>`.

Ребёнок эпика: PR в ветку эпика, не в `main`; нет ветки — создай от свежего `main` и запушь.

## Тип issue

Тип issue выбирает плейбук и префикс заголовка PR. GitHub хранит типы на аккаунте (Settings → Planning → Issue types); шаблон не фиксирует имена, но ждёт их в нижнем регистре.

Прочитай тип до первой правки:

```bash
gh api "repos/{owner}/{repo}/issues/<N>" --jq '.type.name // "Task"'
```

Имя типа совпало с плейбуком в `playbooks/` — прочитай его и работай по нему. Иначе — общий порядок ниже.

`Visual` — направление утверждает человек до реализации: цикл `direction:` и два прохода — в [visual.md](playbooks/visual.md). Без `direction: ok` задача не переходит в `state:review`.

| Type | Заголовок PR | Плейбук |
|---|---|---|
| `Feature` | `feat(...)` | [feature.md](playbooks/feature.md) |
| `Visual` | `feat(...)`, `fix(...)` | [visual.md](playbooks/visual.md) |
| `Bug` | `fix(...)` | [bug.md](playbooks/bug.md) |
| `Refactor` | `refactor(...)` | [refactor.md](playbooks/refactor.md) |
| `Docs` | `docs(...)` | [docs.md](playbooks/docs.md) |
| `Test` | `test(...)` | [test.md](playbooks/test.md) |
| `Perf` | `perf(...)` | [perf.md](playbooks/perf.md) |
| `Chore` | `build(...)`, `ci(...)`, `chore(...)` | [chore.md](playbooks/chore.md) |
| `Task` | любой | плейбука нет, общий порядок ниже |

## Вопросы

Только блокирующие, комментарием к issue:

```text
question: <что непонятно>
options: <A> / <B>
default: <что сделаю без ответа>
impact: <что изменится в Scope/Acceptance/Visual proof>
```

Нет ответа: есть безопасное допущение — запиши `decision: ...` и продолжай; нет — `agents/pipeline human <N> --note "..."`.

## Реализация

- Плейбук типа прочитан до первой правки; общие шаги ниже его не отменяют.
- Ветка задачи уже есть — `git switch <N>/<slug>`, не создавай вторую; открытый PR обнови, второй не открывай.
- Тесты из `Acceptance criteria` первыми: новый тест падает до кода, старые не ослабляй. UI — детерминированный скриншот.
- Меняй пути из `Scope`. Нужен ещё файл — не стоп: добавь пути и причину в `## Изменения Scope` PR, issue не правь. Защищённый путь — стоп, нужен `scope:override`.
- `Verify` по ходу. Перед PR прогони `agents/pipeline verify --issue <N>`: команда запускает `Verify`, пишет лог с commit sha и кодом выхода. Claim продлевает активность в PR и issue; отдельный heartbeat не нужен.
- Скриншоты — в `${TMPDIR:-/tmp}/{{TEMP_SLUG}}/...`, не в репозиторий. Секреты и внешние ассеты не коммить.

## Visual proof

Собери по skill `visual-proof` (`agents/pipeline proof --issue <N>`) и опубликуй комментарием к PR. Режимы `none` и `covered by epic` — в скилле, не дублируй.

## PR

Прогони проверки проекта. Перед PR сверь базу: `git fetch origin` и при необходимости перебазируй ветку на актуальную `origin/main` или ветку эпика, чтобы не создавать конфликт с уже смерженными задачами. В PR: `Closes #N`, что сделано, как проверить, секция `Verify` с командами, результатом, логом и sha, ссылка на пруф и команда сборки (или `none`/`covered by epic`). Затем `agents/pipeline stage <N> review`.

## Когда не использовать

- Нужен вердикт по PR или правки после review — `review` или `fix`.
- Нужен план эпика, задачи или карта — `plan-epic`, `task-authoring` или `roadmap`.
- Нужен финальный PR эпика — `finalize-epic`.
- Задача уже в `state:review`, `state:fix` или закрыта — не начинай заново.