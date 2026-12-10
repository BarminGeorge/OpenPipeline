---
name: author
description: Author procedure — claim an issue, ask blocking questions, implement test-first in scope, run Verify, build Visual proof, open a PR. Use by the author role.
---

# Author

Контракт issue — `.github/ISSUE_TEMPLATE/agent-task.yml`; PR и коммиты — `agents/rules/git.md`; визуальная приёмка — skill `visual-proof`.

## Claim

`python agents/task.py claim <N> --agent <agent> --role author`; ветка `<N>/<slug>`. Захват — метка `claim:author`; снять: `python agents/task.py release <N>`.

Если issue — ребёнок эпика, база ветки — `epic/<эпик>-<slug>`, а PR идёт в неё, не в `main`. Если ветки эпика ещё нет, создай её от свежего `main` и запушь.

## Вопросы

Задавай только блокирующие, в комментарии к issue:

```text
question: <что непонятно>
options: <A> / <B>
default: <что сделаю без ответа>
impact: <что изменится в Scope/Acceptance/Visual proof>
```

Нет ответа: есть безопасное допущение — зафиксируй `decision: ...` и продолжай; нет — `python agents/task.py human <N> --note "..."`.

## Реализация

- Тесты из `Acceptance criteria` первыми; новый тест сначала падает; тесты не ослабляются под реализацию. UI — детерминированный скриншот.
- Меняй ожидаемые пути из `Scope`. Если по ходу нужен ещё файл — это не стоп: добавь его в `## Изменения Scope` PR (пути и причина), issue не правь. Защищённый путь — стоп, нужен `scope:override`.
- `Verify` по ходу; heartbeat не нужен — активность в PR и issue продлевает claim.
- Скриншоты — в `$env:TEMP\{{TEMP_SLUG}}\...`, не в репозиторий; секреты и внешние ассеты не коммить.

## Visual proof

Собери по skill `visual-proof` (`python agents/proof.py --issue <N>`) и опубликуй markdown-пруф комментарием к PR. Правила `none`/`covered by epic` — в `visual-proof`, не дублируй их.

## PR

Прогони проверки из `AGENTS.md`. Открой PR с `Closes #N`, что сделано, как проверить, вывод `Verify`, ссылку на пруф-комментарий и команду сборки (или `none`/`covered by epic`). Затем `python agents/task.py stage <N> review`.
