---
name: finalize-epic
description: "Собирает финальный PR ветки эпика и markdown-пруф для человека. Используй, когда все дети закрыты и эпик в `state:epic-final`. Не используй, когда нужен PR отдельной задачи (`author`) или merge (merge bot)."
---

# Финализация эпика

## Вход

Продолжай только при `state:epic-final` в `brief`.

```bash
OpenPipeline/pipeline children <эпик> --json
```

Все дети закрыты? Нет — сними `state:epic-final` и заверши сессию.

## Ветка и PR

```bash
git fetch origin
git switch epic/<N>-<slug>
git merge --ff-only @{upstream}
gh pr list --state open --head epic/<N>-<slug> --json number,labels
```

Если PR уже ждёт человека, заверши сессию. Иначе обнови существующий PR или создай один после проверки.

## Пруф

Выполни итоговые проверки один раз. Вставь лог под `## Доказательство`. Для старого контракта эпика используй `## Verify`. Укажи SHA, команды, вывод и код выхода.

```bash
OpenPipeline/pipeline proof --issue <эпик> --verify <лог> --out "${TMPDIR:-/tmp}/{{TEMP_SLUG}}/proof/<эпик>.md"
```

Покажи общий сценарий из `Acceptance criteria` issue, результаты по критериям приёмки, ссылки на артефакты и итоговый diff. Для сборки markdown можно использовать skill `visual-proof`. После создания PR опубликуй пруф один раз. При повторном запуске обнови существующий комментарий.

## PR

Тело: `Closes #<эпик>`, «Что сделано», «Доказательство» с результатами итоговой приёмки. Заголовок — в формате коммита.

```bash
gh pr create --base main --head epic/<N>-<slug> --title "..." --body-file <body.md>
```

## Передача

```bash
OpenPipeline/pipeline pr-human <PR> --issue <эпик>
gh issue edit <эпик> --remove-label state:epic-final
```

PR не мержи, эпик не закрывай.

## Когда не использовать

- Не все дети эпика закрыты — finalizer не запускается.
- Нужен PR отдельной задачи — `author`.
- Нужно смержить финальный PR — человек.