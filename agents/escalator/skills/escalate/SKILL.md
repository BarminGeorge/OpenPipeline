---
name: escalate
description: Объясняет человеку, почему задача застряла после трёх раундов `review: changes`: что не сходится, что пробовали и что нужно решить. Используй, когда у задачи `state:escalated`.
---

# Эскалация

## 1. Собери факты

```bash
agents/pipeline show <N> --json
gh pr view <PR> --json body,comments,reviews,reviewDecision,statusCheckRollup
gh api "repos/{owner}/{repo}/pulls/<PR>/comments" --paginate
```

Отдели факты от переписки:

- какие `review: changes` были и что просили;
- какие `fix: accepted/rejected` дали;
- какие треды остались открыты;
- что мешает приёмке: код, контракт, пруф или проверки.

## 2. Объясни человеку

Один комментарий `human: <UTC> — <причина>`:

```text
human: 2026-12-10T12:00:00Z — после трёх раундов не сходится X.
Пробовали: A, B.
Осталось решить: C.
```

Без пересказа всей истории и без обвинений. Человек должен понять решение, которое от него нужно.

## 3. Передай

Есть PR — `agents/pipeline pr-human <PR> --note "..."`. Нет PR — `agents/pipeline human <N> --note "..."`.

Сними claim:

```bash
agents/pipeline release <N>
```

Не запускай другие роли и не мержи PR.
