---
name: finalize-epic
description: Собирает финальный PR ветки эпика и markdown-пруф для человека. Используй, когда эпик в `state:epic-final`, а все его дети закрыты.
---

# Финализация эпика

## 1. Проверь вход

```bash
gh issue view <эпик> --json state,labels
gh issue list --state open --limit 200 --json number,parent
```

Все дети эпика должны быть закрыты. Если нет — сними `state:epic-final` и заверши сессию.

## 2. Ветка и PR

```bash
git fetch origin
git switch epic/<N>-<slug>
git pull --ff-only
gh pr list --state open --head epic/<N>-<slug>
```

Если PR уже есть — используй его. Если нет — создай после пруфа.

## 3. Пруф

```bash
agents/pipeline proof --issue <эпик> --base origin/main --out "${TMPDIR:-/tmp}/{{TEMP_SLUG}}/proof/<эпик>.md"
```

Пруф должен показывать Goal эпика, итоговый diff и визуальную приёмку. Опубликуй его комментарием к финальному PR.

## 4. PR

Тело PR: `Closes #<эпик>`, что сделано, как проверить, `Verify`, `Visual proof`. Заголовок — в формате коммита.

```bash
gh pr create --base main --head epic/<N>-<slug> --title "..." --body-file <body.md>
```

Если PR есть — обнови тело и комментарий с пруфом.

## 5. Передача человеку

```bash
agents/pipeline pr-human <PR> --note "финальный PR эпика #<эпик>: <что смотреть>"
gh issue edit <эпик> --remove-label state:epic-final
```

Не мержи PR и не закрывай эпик.
