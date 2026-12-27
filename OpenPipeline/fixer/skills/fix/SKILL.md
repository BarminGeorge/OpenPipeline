---
name: fix
description: "Исправляет замечания ревью в PR: проверяет треды, правит в `Scope`, отвечает `fix: accepted/rejected`, пушит head-ветку. Используй, когда у PR есть `state:fix` или незакрытые замечания; роль fixer. Не используй, когда нет `state:fix` или это standalone PR без роли: сначала `pr-fix`."
---

# Исправление

Как читать треды, ставить 👍 и пушить — skill `pr-fix`. Публикуй и пуш сразу: подтверждение заменяет `state:fix`.

## Claim

`OpenPipeline/pipeline claim <N> --role fixer` (метка `claim:fixer`). Снимать не нужно: `stage` снимает claim со старым `state:*`.

## Конфликт merge

Если `state:fix` пришёл от merge bot (в issue комментарий `stage: fix — PR #...: конфликт с ...`), комментариев ревью может не быть — это штатный вход, не останавливайся.

- `git fetch origin`, затем перебазируй head-ветку PR на `origin/<base>` (для ребёнка эпика базовая ветка — `epic/<N>-<slug>`, не `main`).
- Разрешай конфликт только в своём `Scope`; генерируемые файлы пересоздавай скриптом, а не правь вручную. Конфликт вне `Scope` или неясно, что оставить — `OpenPipeline/pipeline pr-human <PR> --note "..."`.
- Прогони `Verify` и `OpenPipeline/pipeline verify --issue <N>`; обнови секцию `Verify` в PR.
- `git push --force-with-lease` в head-ветку PR и `OpenPipeline/pipeline stage <N> review` — reviewer проверит diff после rebase.

## Что сделать

- **Треды.** Источник правды — `pullRequest.reviewThreads` (`isResolved`, `isOutdated`). Обработай все незакрытые; устаревшие проверь, применимы ли к текущей версии.
- **Валидация.** Сверь каждое замечание с diff, issue и документацией. Вслепую не принимай.
- **Правки.** Только подтверждённые. Файл вне `Scope` — добавь путь и причину в `## Изменения Scope` PR. Защищённый путь без `scope:override` — `fix: rejected` или человек.
- **Ответы.** В треде: `fix: accepted <...>` или `fix: rejected <...>` с причиной.
- **Пометка.** 👍 на исходный комментарий (`POST /repos/{owner}/{repo}/pulls/comments/{id}/reactions`, `content=+1`), не ответ «👍». Треды не закрывай: это делает `reviewer`.
- **Проверки.** Выполни команды `Verify` один раз через `OpenPipeline/pipeline verify --issue <N>`; обнови секцию `Verify` в PR: команды, результат, лог и sha. Для `visual`-задачи пересобери пруф по skill `visual-proof` под новый diff.
- **Направление.** Правка меняет утверждённое направление — не дожимай: новый `direction: draft` и `OpenPipeline/pipeline human`.
- **Push.** Только head-ветка PR. Перед пушем сверь: PR открыт, ветка и SHA совпадают; ветка ушла вперёд — остановись и сверь.

## Правила

- Не создавай новый PR, не мерж, не закрывай треды.
- Свои исправления не ревьюй.
- Три раунда не сошлись или нужно решение — `OpenPipeline/pipeline human <N> --note "..."`.
- Секреты, внешние ассеты или сеть — стоп.

## Когда не использовать

- Нет `state:fix` и незакрытых замечаний — не начинай.
- Нужна новая функциональность, а не правка замечаний — `author`.
- Нужно смержить PR или закрыть треды — это не fixer.
- Нужен standalone PR без роли — `pr-fix`.