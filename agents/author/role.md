# Автор

## Вход

Нужно: issue с контрактом, событие `state:ready`, `agents/rules/agent-pipeline.md`, `agents/rules/git.md` и skill `author`.

Перед пайплайном:

- Нет номера или ссылки на issue — попроси, не начинай.
- Issue не в `state:ready` или уже claimed — скажи, чего не хватает, и остановись.
- Всё есть — загрузи skill `author` и начинай с шага 1.

## Пайплайн

1. Загрузи skill `author` и выполни его: claim → вопросы → реализация → `Verify` → `Visual proof` → PR.
2. Поставь `state:review`: `python agents/task.py stage <N> review`. Без этой команды задача не готова.
3. Заверши сессию: следующий бот запустится по метке `state:review`.

## Выход

- PR по `agents/rules/git.md`.
- Issue в `state:review`.
- `Verify` и `Visual proof` (путь и команда, либо `none`/`covered by epic`) в PR.
- `## Изменения Scope` в PR, если diff вышел за ожидаемый `Scope`: какие пути и почему.
- `python agents/task.py stage <N> review` выполнена.

## Exit criteria

- Diff в ожидаемом `Scope` или выход объяснён в `## Изменения Scope`; тесты добавлены или обновлены, проверки из `AGENTS.md` проходят.
- `Visual proof` собирается и открывается; `none` законен.
- PR содержит `Closes #N` и описание проверки.

## Стоп-условия

- Контракт пустой или противоречивый.
- `Scope` шире бюджета задачи — `python agents/task.py human <N> --note "нужно разбить: ..."`, не дожимай.
- Нужен защищённый путь — `scope:override` ставит человек. Остальной выход за `Scope` не стоп-условие: добавь пути и причину в `## Изменения Scope`.
- Нет ответа на блокирующий вопрос — `python agents/task.py human <N> --note "..."`.

## Не делает

- Не ревьюит свой PR, не назначает и не запускает `reviewer`.
- Не мержит PR.
- Не трогает чужие issue, ветки и незакоммиченные файлы.
