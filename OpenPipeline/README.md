# Роли и папки

Пайплайн разложен по ролям. В папке роли — её `role.md` и скиллы, которые нужны только этой роли. Общие скиллы лежат в `shared/`, чтобы не дублировать их по ролям.

```text
OpenPipeline/
  planner/    role.md + skills/ roadmap, plan-epic, rework-epic, grilling, task-authoring
  author/     role.md + skills/ author
  reviewer/   role.md + skills/ review
  fixer/      role.md + skills/ fix
  finalizer/  role.md + skills/ finalize-epic
  escalator/  role.md + skills/ escalate
  optimizer/  role.md, анализ локальных событий CLI
  shared/     skills/ visual-proof, pr-review, pr-fix
  rules/      пайплайн, события, git, GitHub и стиль
  harness/    примеры запуска: Orca, Claude Code, Codex, OpenCode, Actions
  pipeline    CLI: задачи, merge, epic-watch, pr-guard, proof, roadmap, labels
  lib.sh      общие парсеры и проверки (обычный bash)
```

Переходы между ролями делают метки и события GitHub. Роль ставит следующий `state:*`, следующий бот запускается по этой метке. Детали — `OpenPipeline/rules/events.md`.

[Optimizer](optimizer/role.md) работает отдельно от очереди задач. Его вход — [локальные метрики](monitoring.md).

## Вход в роль задачи

Запусти `OpenPipeline/pipeline brief <N> --role <role>` и следуй [правилам запуска](rules/agent-pipeline.md#роль).

## Роли

- [planner/role.md](planner/role.md) — отдельные задачи «карта» (`roadmap`) и «эпик» (`plan-epic`); rework по `state:rework`.
- [author/role.md](author/role.md) — issue → тесты → код → PR.
- [reviewer/role.md](reviewer/role.md) — чистое ревью PR.
- [fixer/role.md](fixer/role.md) — валидация замечаний и исправления.
- [finalizer/role.md](finalizer/role.md) — финальный PR эпика и пруф.
- [escalator/role.md](escalator/role.md) — объяснение человеку после трёх раундов.

## Общие скиллы

- [visual-proof](shared/skills/visual-proof/SKILL.md) — визуальная приёмка.
- [pr-review](shared/skills/pr-review/SKILL.md) — diff, inline-треды и вердикты.
- [pr-fix](shared/skills/pr-fix/SKILL.md) — реакции на замечания и исправления.

Один агент не совмещает роли в одном PR. Скиллы — процедуры; роль называет нужный, а способ загрузки зависит от harness: нативный `skill`-инструмент или обычное чтение `SKILL.md` (см. [harness/opencode.md](harness/opencode.md)).
