---
name: author
description: Процедура автора: взять issue, задать блокирующие вопросы, реализовать по тестам в `Scope`, прогнать `Verify`, собрать `Visual proof` и открыть PR. Используй, когда роль author ведёт задачу из `state:ready` до `state:review`.
---

# Автор

Контракт issue — `.github/ISSUE_TEMPLATE/agent-task.yml`; PR и коммиты — `agents/rules/git.md`; визуальная приёмка — skill `visual-proof`.

## Claim

`agents/pipeline claim <N> --agent <agent> --role author`; ветка `<N>/<slug>`. Захват — метка `claim:author`; снять: `agents/pipeline release <N>`.

Если issue — ребёнок эпика, база ветки — `epic/<эпик>-<slug>`, а PR идёт в неё, не в `main`. Если ветки эпика ещё нет, создай её от свежего `main` и запушь.

## Вопросы

Задавай только блокирующие, в комментарии к issue:

```text
question: <что непонятно>
options: <A> / <B>
default: <что сделаю без ответа>
impact: <что изменится в Scope/Acceptance/Visual proof>
```

Нет ответа: есть безопасное допущение — зафиксируй `decision: ...` и продолжай; нет — `agents/pipeline human <N> --note "..."`.

## Реализация

- Тесты из `Acceptance criteria` первыми; новый тест сначала падает; тесты не ослабляются под реализацию. UI — детерминированный скриншот.
- Меняй ожидаемые пути из `Scope`. Если по ходу нужен ещё файл — это не стоп: добавь его в `## Изменения Scope` PR (пути и причина), issue не правь. Защищённый путь — стоп, нужен `scope:override`.
- `Verify` по ходу; heartbeat не нужен — активность в PR и issue продлевает claim.
- Скриншоты — в `$env:TEMP\{{TEMP_SLUG}}\...`, не в репозиторий; секреты и внешние ассеты не коммить.

## Visual proof

Собери по skill `visual-proof` (`agents/pipeline proof --issue <N>`) и опубликуй markdown-пруф комментарием к PR. Правила `none`/`covered by epic` — в `visual-proof`, не дублируй их.

## PR

Прогони проверки проекта. Открой PR с `Closes #N`, что сделано, как проверить, вывод `Verify`, ссылку на пруф-комментарий и команду сборки (или `none`/`covered by epic`). Затем `agents/pipeline stage <N> review`.
