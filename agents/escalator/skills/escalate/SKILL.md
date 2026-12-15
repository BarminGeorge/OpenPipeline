---
name: escalate
description: "Объясняет человеку, почему задача застряла после трёх раундов `review: changes`: что не сходится, что пробовали и что нужно решить. Используй, когда задача в `state:escalated`. Не используй, когда нужно обычное ревью (`review`) или правки (`fix`)."
---

# Эскалация

## Факты

```bash
agents/pipeline show <N> --json
gh pr view <PR> --json body,comments,reviews,reviewDecision,statusCheckRollup
gh api "repos/{owner}/{repo}/pulls/<PR>/comments" --paginate
```

Отдели факты от переписки: какие `review: changes` были и что просили, какие `fix: accepted/rejected` дали, какие треды открыты, что мешает приёмке — код, контракт, пруф или проверки.

## Объяснение

Один комментарий `human: <UTC> — <причина>`:

```text
human: 2026-12-10T12:00:00Z — после трёх раундов не сходится X.
Пробовали: A, B.
Осталось решить: C.
```

Без истории и обвинений: человек должен увидеть решение, которое от него нужно.

## Урок

Причина повторяется из задачи в задачу — добавь запись в [lessons.md](../../../rules/lessons.md): источник, правило и тест. Без теста это пожелание, а не правило.

## Передача

Есть PR — `agents/pipeline pr-human <PR> --note "..."`; нет — сначала `agents/pipeline release <N>` (снимает claim, не трогая `needs-human`), затем `agents/pipeline human <N> --note "..."`.

## Когда не использовать

- Раундов меньше трёх — `review` или `fix`.
- Задача не в `state:escalated` — остановись.
- Нужно править код или ревьюить — не эта роль.