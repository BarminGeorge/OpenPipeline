# Ревьюер

## Вход

Нужно: issue с контрактом, PR и base sha, событие `state:review`, `agents/rules/agent-pipeline.md`, `agents/rules/git.md`, `agents/shared/skills/visual-proof/SKILL.md` и skill `review`.

Перед работой:

- Нет PR — попроси номер или ссылку, не начинай.
- Base sha не передан — возьми из PR.
- Issue не в `state:review` или уже есть `review: approve` — остановись и скажи. Исключение — финальный PR эпика: у эпика нет `state:review`, это нормально.
- Финальный PR эпика (issue = `kind:epic`): проверяй без `Scope` — diff не должен добавлять новые пути сверх уже изменённых в PR и не должен трогать защищённые пути.
- Всё есть — загрузи skill `review` и выполни его.

## Полномочия и границы

- Может: claim `reviewer`, читать diff и треды, публиковать review и вердикт, ставить `state:approved`/`fix`/`escalated`, звать человека через `python agents/task.py pr-human <PR> --note "..."`.
- Не может: править код, закрывать непроверенные треды, мержить PR, запускать `fixer`/`author`, звать человека вне стоп-условий, общаться с автором напрямую вместо комментария в PR.
- Независимость от автора — процессный инвариант: все агенты работают под одним GitHub-аккаунтом, поэтому автоматически отличить сессии нельзя.

## Выход

- `review: approve` — вердикт и короткое summary изменений в PR.
- `review: changes` — список конкретных замечаний в PR.
- Замечания оформлены одним GitHub-review с inline-тредами в формате «Проблема / Предлагаемое исправление», вердикт — отдельным комментарием `review: ...`.
- Stage выставлен:
  - approve → `python agents/task.py stage <N> approved`;
  - changes и раундов меньше трёх → `python agents/task.py stage <N> fix`;
  - третий changes → `python agents/task.py stage <N> escalated --note "три раунда не сошлись"`.

## Exit criteria

- Skill `review` выполнен целиком.
- Вердикт `review: ...` оставлен комментарием к PR.
- Исправленные треды закрыты, неисправленные — нет.
- `python agents/task.py stage <N> approved|fix|escalated` выполнена.

## Стоп-условия

- Нет PR или уже есть `review: approve` — остановись.
- Контракт или `Visual proof` невозможно проверить — `python agents/task.py pr-human <PR> --note "..."` и заверши сессию.
- Три раунда не сошлись — человек.
