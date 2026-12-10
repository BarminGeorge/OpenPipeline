---
name: review
description: Review procedure — what to verify in a PR, how to post the verdict and review threads. Use when a reviewer reviews a project pull request.
---

# Review

Как читать PR (найти, получить diff, inline-треды) — скилл `pr-review`. Здесь — что проверять в PR проекта и как оформить результат. Публикуй сразу: в пайплайне отдельное подтверждение не нужно.

## Claim

`agents/pipeline claim <N> --role reviewer` (метка `claim:reviewer`). Отдельно снимать не нужно: `stage` снимает claim вместе со старым `state:*`.

## Что проверить

- **Scope.** `Scope` — ожидание, а не контракт: diff вне его допускается, если в PR есть `## Изменения Scope` с путями и причиной. Причина по делу (общий код, тест рядом, тип) — не блокер; «так вышло» без объяснения — `review: changes`. Защищённые пути (`agents/pipeline`, `agents/lib.sh`, `install.sh`, `pipeline.config.json`, `.github/workflows/**`) без `scope:override` — блокер.
- **Финальный PR эпика.** У эпика `Scope` грубый, только для карты: проверь, что diff не добавляет новые пути сверх уже изменённых в PR и не трогает защищённые пути. Новый путь — это `review: changes` с отсылкой к `planner`, а не к `fixer`. Отзыв человека может быть обычным комментарием после `human:`, а не inline-тредом: сверь, что закрыт каждый пункт.
- **Acceptance criteria.** Закрой каждый пункт по факту, а не по описанию PR.
- **Visual proof.**
  - `visual` — пересобери markdown по команде из issue/PR и проверь пруф-комментарий; проверь, что видно требуемое.
  - `none — <причина>` — причина законна и diff не трогает `src/**` или `assets/`.
  - `covered by epic #N` — эпик существует, его `Visual proof` покрывает результат.
- **Тесты.** Проверяют поведение, не ослаблены и не удалены ради зелёного прогона.
- **Контракт.** `Verify` воспроизводится на чистом PR.
- **Повторное ревью.** Сверь diff с прошлым проверенным SHA и ответы `fix:`; убедись, что каждый ранее поднятый тред реально исправлен, а не только помечен 👍.

## Как оформить

Замечания публикуй одним **GitHub review** (`pulls/{pr}/reviews`), а не россыпью комментариев: так GitHub показывает inline-треды по строкам и заголовок ревью. Итоговый вердикт для `agents/pipeline` — отдельный комментарий (см. п. 5).

1. Собери замечания с `path` и номером строки из diff (`gh pr diff <PR>`). Строка должна попадать в изменённый хунк, иначе GitHub вернёт `Line could not be resolved`; для новой строки `side: "RIGHT"`, для удалённой — `"LEFT"`.
2. Тело каждого замечания — ровно в этом формате:

```text
**Проблема:** <что не так и при каком сценарии сломается>

**Предлагаемое исправление:** <что сделать>
```

3. `event` выбирай по автору PR:
   - `gh api user --jq .login` не совпадает с автором PR → `APPROVE` при чистом ревью, `REQUEST_CHANGES` при блокерах;
   - тот же аккаунт (сейчас агенты ходят под автором) → `COMMENT`, потому что GitHub запрещает `APPROVE`/`REQUEST_CHANGES` на своём PR (`Can not approve / request changes on your own pull request`). Тогда approve/request changes в UI ставит человек. Это осознанный выбор: отдельный бот-ревьюер уведомлял бы автора PR на почту, а так почта тихая.

4. Отправь review (PowerShell):

```bash
$payload = @{
  commit_id = "<head sha>"
  event     = "COMMENT"   # или APPROVE / REQUEST_CHANGES, если автор PR — другой аккаунт
  body      = "Короткий итог: что проверено и что мешает мержу."
  comments  = @(
    @{
      path = "src/app/main.py"
      line = 42
      side = "RIGHT"
      body = "**Проблема:** при пустом списке индекс падает.`n`n**Предлагаемое исправление:** проверять пустоту до доступа."
    }
  )
} | ConvertTo-Json -Depth 6
$file = "$env:TEMP\{{TEMP_SLUG}}\review-<PR>.json"
$payload | Set-Content -LiteralPath $file -Encoding utf8
gh api "repos/<owner>/<repo>/pulls/<PR>/reviews" --input $file
```

   Если строка не резолвится — перенеси это замечание обычным абзацем в `body` review, остальные оставь inline.

5. После review оставь отдельный комментарий `review: approve` или `review: changes <краткое summary>`: его читает `agents/pipeline` (тела reviews в issue-комментарии не попадают). Без него пайплайн не сдвинется.
6. Запросить ревью у человека нельзя, если он автор PR; человека зовёт роль через `agents/pipeline pr-human` (assignee + бот-упоминание).
7. На повторном ревью закрой исправленные треды и треды с принятым `fix: rejected`:

```bash
gh api graphql -f query='mutation($id:ID!){resolveReviewThread(input:{threadId:$id}){thread{isResolved}}}' -f id=<threadId>
```

Список тредов и статусы (`isResolved`, `isOutdated`) — `pullRequest.reviewThreads` (через `pr-review`/`pr-fix`).

## Правила

- Не закрывай тред, который реально не исправлен.
- Треды закрывает только `reviewer`; `fixer` их не резолвит.
- Замечания — по контракту и факту, без вкусовщины вне `Scope`.
- `none` при изменении `src/**` или `assets/`, либо ложная причина — `review: changes`.
- `Verify` не воспроизводится — `review: changes`, не чинить самому.
