# Git

## Приоритет

Это дефолтные правила шаблона. Проект может переопределить любое правило в [git.override.md](git.override.md); при конфликте побеждает override. `default_branch` и защищённые пути задаёт `pipeline.config.json`; если основная ветка не `main`, читай `main` ниже как `default_branch`.

## Ветки и main

- Основная ветка — `default_branch` из `pipeline.config.json` (дефолт `main`). Прямой push в неё запрещён.
- Одна задача — одна ветка и один PR. Ветка задачи: `<номер issue>/<краткий смысл>`.
- Номер — из issue, смысл — 2–4 слова латиницей через дефис: `1/metrics`, `12/user-avatar`.
- Эпик ведёт отдельная ветка `epic/<номер эпика>-<краткий смысл>` от свежего `main`.
- Дети эпика ветвятся от ветки эпика и вливаются в неё, а не в `main`.
- Прямая задача без эпика ветвится от `main` и вливается в `main`.
- После merge head-ветка удаляется workflow `delete-branch.yml`; локальную копию удали.
- Если workflow выключен, включи в настройках GitHub `Automatically delete head branches`.
- В новом клоне включи хук, который блокирует прямой push в `main`: `git config core.hooksPath .githooks`.
- База PR — своя ветка: дети эпика → ветка эпика, финальный PR эпика и прямые задачи → `main`.

## Ветка эпика

- Ветку `epic/<N>-<slug>` создаёт первый `author` от свежего `main`, если её ещё нет, и пушит.
- Автор подзадачи берёт базой ветку эпика, а не `main`.
- Merge bot squash-мержит подзадачу в ветку эпика после `state:approved` и зелёного CI.
- GitHub закрывает issue по `Closes #N` только при merge в default-ветку. Merge в ветку эпика issue не закрывает: merge bot закрывает issue явно.
- Все дети смержены — finalizer открывает один PR `epic/...` → `main` с `Closes #<эпик>`, markdown-пруфом эпика и назначает человека.
- Человек смотрит пруф и мержит PR в `main`. Этот merge закрывает эпик.
- Отклонённый финальный PR не закрывается и не пересоздаётся: переделка идёт в той же ветке и PR, новые дети ветвятся от неё же. Закрытый без merge PR переоткрывает finalizer.
- Защищённые проверки (`PR guard`, CI) должны запускаться из `main`. До отдельной правки workflow guard берётся из base-ветки, поэтому ветку эпика ведёт только merge bot.


## Коммиты

Формат:

```text
тип(место): что именно исправлено
```

- Тип: `feat`, `fix`, `docs`, `test`, `refactor`, `perf`, `build`, `ci`, `chore`, `revert`.
- Место: область репозитория — `ui`, `api`, `data`, `infra`, `docs`, `deps` и т.п.
- Что именно: императив, без точки, до 72 символов.
- Один коммит — одно логическое изменение. Не смешивай форматирование, рефакторинг и поведение.
- Тело — зачем и что поменялось. Breaking change — блоком `BREAKING CHANGE:`.
- Номер issue — в PR через `Closes #N`, не обязательно в каждом коммите.

Примеры:

```text
feat(ui): add user avatar
fix(api): reject expired tokens
test(ui): cover empty state
docs(git): describe branch and commit rules
ci(release): build artifacts on version tags
chore(deps): bump dependency to 1.2.1
```

## Pull request

- База — своя ветка из раздела «Ветки и main», заголовок в формате коммита.
- Тело — `.github/pull_request_template.md`: `Closes #N`, что сделано, как проверить, `Verify`, `Visual proof`.
- CI запускает `python -m compileall -q agents tests`, `python -m unittest discover -s tests` и `python agents/check_docs.py`: компиляцию Python, unit-тесты `tests` и проверку относительных ссылок в документации. Добавь свои fmt/lint/test своего стека перед этими шагами — их и запустит CI.
- `PR guard` проверяет `Closes #N`, поля контракта, diff в ожидаемом `Scope`, защищённые файлы, новые ассеты и секреты. Выход за `Scope` не блокер, если автор объяснил причину в `## Изменения Scope` PR. Для детей эпика guard должен браться из `main`, а не из ветки эпика.
- Правка `agents/task.py`, `agents/merge.py`, `agents/epic_watch.py`, `agents/pr_guard.py`, `agents/common.py`, `agents/config.py`, `agents/check_docs.py`, `agents/proof.py`, `agents/labels.py`, `agents/roadmap.py`, `pipeline.config.json` и `.github/workflows/**` требует метки `scope:override` (её ставит человек с write-доступом). Список задаётся в `pipeline.config.json`.
- Merge — squash. Подзадачу эпика merge bot мержит в ветку эпика. Прямые `visual`-задачи и финальный PR эпика мержит человек. Прямые `none`-задачи мержит merge bot в `main`. `author`, `reviewer` и `fixer` не мержат.
- Merge команда: `gh pr merge <PR> --squash --delete-branch`; head-ветка удаляется, локальную копию удали.
- Перед PR локально: `python -m compileall -q agents`, тесты проекта и `python agents/check_docs.py`. `python agents/pr_guard.py` можно прогнать с `PR_BODY`/`PR_BRANCH`/`BASE`/`PR_NUMBER`.

## Теги и релизы

- Версия — SemVer, тег `vMAJOR.MINOR.PATCH`: `v0.1.0`, `v1.2.3`.
- Тег ставится только на `main` после merge и не переставляется; ошибка — новый патч-тег.
- Если в проекте есть release-workflow, повесь его на push тега: тесты, сборка, архив и GitHub Release. В шаблон он не входит — артефакты зависят от стека.

## Совместимость

Старые ветки `agent/<N>-<slug>` пока проходят `PR guard`; новые ветки — `<N>/<slug>`. Ветка без slug (`<N>`) больше не принимается.
