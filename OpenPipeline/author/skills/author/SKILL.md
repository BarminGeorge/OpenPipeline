---
name: author
description: "Выполняет задачу из GitHub Issue до PR: читает контракт, задаёт блокирующие вопросы, пишет тесты и код в `Scope`, прогоняет `Verify` и собирает `Visual proof`. Используй, когда задача в `state:ready` и нужен PR; роль author ведёт переход `ready → review`. Не используй, когда нужен ревью, правка после review или планирование: это `review`, `fix`, `plan-epic`."
---

# Автор

Контракт issue — [agent-task.yml](../../../../.github/ISSUE_TEMPLATE/agent-task.yml); PR и коммиты — `OpenPipeline/rules/git.md`; пруф — skill `visual-proof`.

## Claim

`OpenPipeline/pipeline claim <N> --role author`. После claim выбери ветку `<N>/<slug>`.

Ребёнок эпика: PR в ветку эпика, не в `main`; нет ветки — создай от свежего `main` и запушь.

## Тип issue

Открой плейбук из `brief` до первой правки. Он задаёт формат заголовка PR. Для `Task` действует общий порядок.

`Visual` — направление утверждает человек до реализации: цикл `direction:` и два прохода — в [visual.md](playbooks/visual.md). Без `direction: ok` задача не переходит в `state:review`.

## Вопросы

Безопасное допущение запиши в PR и продолжай. Если без решения человека работа остановится, собери вопросы, варианты и влияние на результат в один файл. Выполни `OpenPipeline/pipeline human <N> --note-file questions.md` и заверши сессию. Команда сама опубликует вопрос.

## Реализация

- Ветка задачи уже есть — `git switch <N>/<slug>`, не создавай вторую; открытый PR обнови, второй не открывай.
- Тесты из `Acceptance criteria` первыми: новый тест падает до кода, старые не ослабляй. UI — детерминированный скриншот.
- Меняй пути из `Scope`. Нужен ещё файл — не стоп: добавь пути и причину в `## Изменения Scope` PR, issue не правь. Защищённый путь — стоп, нужен `scope:override`.
- Скриншоты — в `${TMPDIR:-/tmp}/{{TEMP_SLUG}}/...`, не в репозиторий. Секреты и внешние ассеты не коммить.

## Visual proof

Собери по skill `visual-proof` (`OpenPipeline/pipeline proof --issue <N>`) и опубликуй комментарием к PR. Режимы `none` и `covered by epic` — в скилле, не дублируй.

## PR

Перед PR сверь базу: `git fetch origin` и при необходимости перебазируй ветку на актуальную `origin/main` или ветку эпика, чтобы не создавать конфликт с уже смерженными задачами.

На итоговом коммите один раз выполни `OpenPipeline/pipeline verify --issue <N>`. Вставь содержимое проверенного лога под `## Verify` как есть. Блок кода и SHA уже внутри. Укажи `Closes #<N>`, результат и пруф или причину `none`. Затем `OpenPipeline/pipeline stage <N> review` снимает claim.

## Когда не использовать

- Нужен вердикт по PR или правки после review — `review` или `fix`.
- Нужен план эпика, задачи или карта — `plan-epic`, `task-authoring` или `roadmap`.
- Нужен финальный PR эпика — `finalize-epic`.
- Задача уже в `state:review`, `state:fix` или закрыта — не начинай заново.