# Git

Ветка по умолчанию задаётся в `pipeline.config.json` (`default_branch`); ниже для примера `main`.

## Ветки и main

- Основная ветка — `main`. Прямой push в `main` запрещён.
- Рабочая ветка — ветка под issue и PR: `<номер issue>/<короткий slug>`.
- Ветка привязана к issue; slug — 2–4 слова, отражающих суть: `1/metrics`, `12/user-legend`.
- После merge PR head-ветка удаляется workflow `.github/workflows/delete-branch.yml`; локальную удаляй сам.
- Если workflow отключён, включи в настройках GitHub `Automatically delete head branches`.
- В новом клоне включи хук, который запрещает прямой push в `main`: `make setup` (ставит `core.hooksPath=.githooks`).
- PR всегда в `main`. Перед PR ветка обновлена от `origin/main`.

## Коммиты

Формат:

```text
тип(область): что изменилось
```

- Типы: `feat`, `fix`, `docs`, `test`, `refactor`, `perf`, `build`, `ci`, `chore`, `revert`.
- Область: короткая зона проекта — `<area>` из `pipeline.config.json` или имя модуля.
- Не больше строки: императив, без точки, до 72 символов.
- Тело — почему, а не что. Не смешивай форматирование, рефакторинг и поведение.
- Ломающее изменение — суффикс `!` и `BREAKING CHANGE:` в теле.
- Номер issue — в PR через `Closes #N`, не обязательно в каждом коммите.

Примеры:

```text
feat(ui): add legend toggle
fix(api): keep empty filter valid
test(ui): cover timeline state
docs(git): describe branch and commit rules
ci(release): build artifacts on version tags
chore(deps): bump runtime minor
```

## Pull request

- База — `main`, шаблон — `.github/pull_request_template.md`: `Closes #N`, что сделано, как проверить, `Verify`, `Visual proof`.
- CI запускает `make check`: Python-проверки, unit-тесты инструментов и ссылки в docs. Добавь в `make check` свои fmt/lint/test.
- `PR guard` проверяет `Closes #N`, ветку, diff на соответствие `Scope`, защищённые файлы, ассеты и секреты. Guard исполняется из checkout базовой ветки, поэтому PR не может ослабить его, правя `agents/pr_guard.py`.
- Защищённые файлы из `protected_paths`/`protected_prefixes` в `pipeline.config.json` требуют `scope:override` (метку ставит человек с write-доступом).
- Merge — squash. `visual`-задачи и эпики мержит человек после ревью; `none` и подзадачи эпика мержит `dispatcher` после `review: approve` и зелёного CI. `author`, `reviewer`, `fixer` не мержат.
- Merge команда: `gh pr merge <PR> --squash --delete-branch`; head-ветка удаляется, локальную удаляй сам.
- Перед PR обязательно: `make check`. `make pr-guard` можно гонять локально с `PR_BODY`/`PR_BRANCH`/`BASE`/`PR_NUMBER`.

## Теги и релизы

- Версии — SemVer, тег `vMAJOR.MINOR.PATCH`: `v0.1.0`, `v1.2.3`.
- Тег ставится только на `main` после merge и проверок; ошибка — новый patch-тег.
- Push тега запускает `.github/workflows/release.yml` (если добавишь): проверка, сборка, GitHub Release. Workflow должен проверять, что тег предок `origin/main`.
- Артефакты релиза — под свой проект; имя и содержимое определи в workflow.

## Несовместимость

Ветки `agent/<N>-<slug>` допускает `PR guard`; обычные — `<N>/<slug>`. Часть после slug (`<N>`) должна быть номером issue.
