---
name: finalize-epic
description: Собирает финальный PR эпика и markdown-пруф для человека. Use when an epic has state:epic-final and all children are closed.
---

# Финализация эпика

## 1. Проверь вход

```powershell
gh issue view <эпик> --json state,labels
gh issue list --state open --limit 200 --json number,parent
```

Все дети эпика должны быть закрыты. Если нет — сними `state:epic-final` и заверши сессию.

## 2. Ветка и PR

```powershell
git fetch origin
git switch epic/<N>-<slug>
git pull --ff-only
gh pr list --state open --head epic/<N>-<slug>
```

Если PR уже есть — используй его. Если нет — создай после пруфа.

## 3. Пруф

```powershell
python agents/proof.py --issue <эпик> --base origin/main --out $env:TEMP\proof\<эпик>.md
```

Пруф должен показывать Goal эпика, итоговый diff и визуальную приёмку. Опубликуй его комментарием к финальному PR.

## 4. PR

Тело PR: `Closes #<эпик>`, что сделано, как проверить, `Verify`, `Visual proof`. Заголовок — в формате коммита.

```powershell
gh pr create --base main --head epic/<N>-<slug> --title "..." --body-file <body.md>
```

Если PR есть — обнови тело и комментарий с пруфом.

## 5. Передача человеку

```powershell
python agents/task.py pr-human <PR> --note "финальный PR эпика #<эпик>: <что смотреть>"
gh issue edit <эпик> --remove-label state:epic-final
```

Не мержи PR и не закрывай эпик.
