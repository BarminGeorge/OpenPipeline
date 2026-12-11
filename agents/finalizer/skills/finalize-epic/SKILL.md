---
name: finalize-epic
description: Собирает финальный PR ветки эпика и markdown-пруф для человека. Используй, когда все дети закрыты и эпик в `state:epic-final`. Не используй, когда нужен PR отдельной задачи (`author`) или merge (merge bot).
---

# Финализация эпика

## Вход

```bash
gh issue view <эпик> --json state,labels
gh issue list --state open --limit 200 --json number,parent
```

Все дети закрыты? Нет — сними `state:epic-final` и заверши сессию.

## Ветка и PR

```bash
git fetch origin
git switch epic/<N>-<slug>
git pull --ff-only
gh pr list --state open --head epic/<N>-<slug>
```

PR уже есть — обновляй тело и комментарий с пруфом. Нет — создай после пруфа.

## Пруф

```bash
agents/pipeline proof --issue <эпик> --base origin/main --out "${TMPDIR:-/tmp}/{{TEMP_SLUG}}/proof/<эпик>.md"
```

Пруф показывает Goal эпика, итоговый diff и приёмку (skill `visual-proof`). Опубликуй его комментарием к PR.

## PR

Тело: `Closes #<эпик>`, что сделано, как проверить, `Verify`, `Visual proof`. Заголовок — в формате коммита.

```bash
gh pr create --base main --head epic/<N>-<slug> --title "..." --body-file <body.md>
```

## Передача

```bash
agents/pipeline pr-human <PR> --note "финальный PR эпика #<эпик>: <что смотреть>"
gh issue edit <эпик> --remove-label state:epic-final
```

PR не мержи, эпик не закрывай.

## Когда не использовать

- Не все дети эпика закрыты — finalizer не запускается.
- Нужен PR отдельной задачи — `author`.
- Нужно смержить финальный PR — человек.