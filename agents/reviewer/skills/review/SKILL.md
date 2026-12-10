---
name: review
description: Процедура ревью: что проверить в PR, как опубликовать вердикт и треды замечаний. Используй, когда роль reviewer ревьюит PR проекта.
---

# Ревью

Чтение PR — skill `pr-review`; здесь — что проверять и как оформить. Публикуй сразу: подтверждение в пайплайне не нужно. `Visual proof` не проверяй: пруф для человека, а `none` на путях проекта ловит `PR guard`.

## Claim

`agents/pipeline claim <N> --role reviewer` (метка `claim:reviewer`). Снимать не нужно: `stage` снимает claim со старым `state:*`.

## Что проверить

- **Scope.** `Scope` — ожидание, не контракт: diff вне его допустим с `## Изменения Scope` и причиной. Причина по делу (общий код, тест рядом, тип) — не блокер; «так вышло» — `review: changes`. Защищённые пути (`agents/pipeline`, `agents/lib.sh`, `install.sh`, `pipeline.config.json`, `.github/workflows/**`) без `scope:override` — блокер.
- **Acceptance criteria.** Закрой каждый пункт по факту, не по описанию PR.
- **Тесты.** Проверяют поведение, не ослаблены и не удалены ради зелёного прогона.
- **Контракт.** `Verify` воспроизводится на чистом PR.
- **Повторное ревью.** Сверь diff с прошлым SHA и ответы `fix:`: каждый старый тред реально исправлен, а не только помечен 👍.

## Как оформить

Замечания — одним **GitHub review** (`pulls/{pr}/reviews`), не россыпью комментариев: так видны inline-треды и заголовок ревью. Вердикт для `agents/pipeline` — отдельно (п. 6).

1. Собери замечания с `path` и строкой из diff (`gh pr diff <PR>`). Строка должна попадать в изменённый хунк, иначе `Line could not be resolved`; новая строка — `side: "RIGHT"`, удалённая — `"LEFT"`.
2. Тело замечания — ровно так:

```text
**Проблема:** <что не так и при каком сценарии сломается>

**Предлагаемое исправление:** <что сделать>
```

3. `event` — по автору PR. Сверь `gh api user --jq .login` с автором:
   - другой аккаунт → `APPROVE` при чистом ревью, `REQUEST_CHANGES` при блокерах;
   - тот же аккаунт (агенты ходят под автором) → `COMMENT`: GitHub запрещает approve на своём PR. Approve в UI ставит человек.

4. Заголовок review — первая строка `body`: отдельного title у review нет. Номер — число прошлых вердиктов + 1:

```bash
gh api "repos/<owner>/<repo>/issues/<PR>/comments" --paginate \
  --jq '[.[] | select(.body | test("^review: (approve|changes)"))] | length + 1'
```

- чисто → `# ✅ APPROVE — ревью <номер>`
- блокеры → `# ❌ НУЖНЫ ИЗМЕНЕНИЯ — ревью <номер>`

5. Отправь review (PowerShell):

```bash
$n = gh api "repos/<owner>/<repo>/issues/<PR>/comments" --paginate `
  --jq '[.[] | select(.body | test("^review: (approve|changes)"))] | length + 1'
$verdict = "✅ APPROVE"   # или "❌ НУЖНЫ ИЗМЕНЕНИЯ"
$payload = @{
  commit_id = "<head sha>"
  event     = "COMMENT"   # или APPROVE / REQUEST_CHANGES, если автор PR — другой аккаунт
  body      = "# $verdict — ревью $n`n`nКороткий итог: что проверено и что мешает мержу."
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

   Строка не резолвится — перенеси это замечание в `body`, остальные оставь inline.

6. Отдельный комментарий `review: approve` или `review: changes <summary>`: его читает `agents/pipeline`, тела reviews туда не попадают. Без него пайплайн не сдвинется.
7. Ревью у автора PR не запросишь; человека зовёт роль через `agents/pipeline pr-human`.
8. На повторном ревью закрой исправленные треды и треды с принятым `fix: rejected`:

```bash
gh api graphql -f query='mutation($id:ID!){resolveReviewThread(input:{threadId:$id}){thread{isResolved}}}' -f id=<threadId>
```

Статусы тредов (`isResolved`, `isOutdated`) — `pullRequest.reviewThreads`.

## Правила

- Не закрывай тред, который не исправлен.
- Треды закрывает только `reviewer`; `fixer` их не резолвит.
- Замечания — по контракту и факту, без вкусовщины вне `Scope`.
- `Verify` не воспроизводится — `review: changes`, не чинить самому.
