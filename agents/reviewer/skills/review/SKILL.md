---
name: review
description: "Ревьюит pull request по контракту issue: `Scope`, Acceptance criteria, тесты, `Verify` и треды. Используй, когда есть открытый PR и нужен вердикт approve или changes; роль reviewer ведёт `state:review`. Не используй, когда нужен только diff без вердикта (`pr-review`) или правки (`fix`)."
---

# Ревью

Чтение PR — skill `pr-review`; здесь — что проверять и как оформить. Публикуй сразу: подтверждение в пайплайне не нужно. `Visual proof` не проверяй: пруф для человека, а `none` на путях проекта ловит `PR guard`.

## Claim

`agents/pipeline claim <N> --role reviewer` (метка `claim:reviewer`). Снимать не нужно: `stage` снимает claim со старым `state:*`.

## Что проверить

- **Scope.** `Scope` — ожидание, не контракт: diff вне его допустим с `## Изменения Scope` и причиной. Причина по делу (общий код, тест рядом, тип) — не блокер; «так вышло» — `review: changes`. Защищённые пути (`agents/pipeline`, `agents/lib.sh`, `install.sh`, `pipeline.config.json`, `.github/workflows/**`) без `scope:override` — блокер.
- **Acceptance criteria.** Закрой каждый пункт по факту, не по описанию PR.
- **Тесты.** Проверяют поведение, не ослаблены и не удалены ради зелёного прогона.
- **Контракт.** `Verify` воспроизводится на чистом PR: сверь команды, результат и sha с diff. Нет лога или он от другого sha — `review: changes`.
- **Повторное ревью.** Сверь diff с прошлым SHA и ответы `fix:`: каждый старый тред реально исправлен, а не только помечен 👍.
- **Повтор.** То же замечание видно второй раз — предложи запись в [lessons.md](../../../rules/lessons.md) с правилом и тестом, не только новый тред.

## Как оформить

Замечания — одним **GitHub review** (`pulls/{pr}/reviews`), не россыпью комментариев: так видны inline-треды и заголовок ревью. Заголовок и тело этого review — единственный вердикт для `agents/pipeline`; отдельный комментарий `review: ...` не пиши.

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
gh api "repos/<owner>/<repo>/pulls/<PR>/reviews" --paginate \
  --jq '[.[] | select((.body // "") | test("^# .*(APPROVE|НУЖНЫ ИЗМЕНЕНИЯ)"))] | length + 1'
```

- чисто → `# ✅ APPROVE — ревью <номер>`
- блокеры → `# ❌ НУЖНЫ ИЗМЕНЕНИЯ — ревью <номер>`

Заголовок review — это и есть вердикт для `agents/pipeline`: отдельный комментарий `review: approve` или `review: changes` не публикуй.

5. Отправь review одной командой `gh api`; JSON собери через `jq`:

```bash
pr=<PR>
sha=$(gh pr view "$pr" --json headRefOid --jq .headRefOid)
n=$(gh api "repos/<owner>/<repo>/pulls/$pr/reviews" --paginate \
  --jq '[.[] | select((.body // "") | test("^# .*(APPROVE|НУЖНЫ ИЗМЕНЕНИЯ)"))] | length + 1')
file="${TMPDIR:-/tmp}/{{TEMP_SLUG}}/review-$pr.json"
mkdir -p "$(dirname "$file")"
jq -n --arg sha "$sha" --arg body "# ✅ APPROVE — ревью $n" \
  --argjson comments '[
    {path:"src/app/main.py", line:42, side:"RIGHT",
     body:"**Проблема:** при пустом списке индекс падает.\n\n**Предлагаемое исправление:** проверять пустоту до доступа."}
  ]' \
  '{commit_id:$sha, event:"COMMENT", body:$body, comments:$comments}' >"$file"
gh api "repos/<owner>/<repo>/pulls/$pr/reviews" --input "$file"
```

   `event` и заголовок меняй по правилам выше. Строка не резолвится — перенеси это замечание в `body`, остальные оставь inline.

   `body` пиши в отдельный UTF-8 файл через `write`/`jq` и проверь перед отправкой (`jq -r .body "$file"`): инлайн-строки в PowerShell/Python портят обратные кавычки и `\u000b`. Опубликованный review нельзя отредактировать или удалить. Если body всё же испорчен, не публикуй второй review «для исправления» — сообщи человеку и оставь один вердикт.

6. Ревью у автора PR не запросишь; человека зовёт роль через `agents/pipeline pr-human`.
7. На повторном ревью закрой исправленные треды и треды с принятым `fix: rejected`:

```bash
gh api graphql -f query='mutation($id:ID!){resolveReviewThread(input:{threadId:$id}){thread{isResolved}}}' -f id=<threadId>
```

Статусы тредов (`isResolved`, `isOutdated`) — `pullRequest.reviewThreads`.

## Правила

- Не закрывай тред, который не исправлен.
- Треды закрывает только `reviewer`; `fixer` их не резолвит.
- Замечания — по контракту и факту, без вкусовщины вне `Scope`.
- `Verify` не воспроизводится — `review: changes`, не чинить самому.

## Когда не использовать

- Нужен только diff и замечания в чате без вердикта и stage — `pr-review`.
- Нужно править код — `fix`.
- PR — эпик или финальный PR эпика: его смотрит человек.
- PR твой собственный: не ревьюй свой PR.