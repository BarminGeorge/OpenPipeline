# Роли и папки

Пайплайн разложен по ролям. В папке роли — её `role.md` и скиллы, которые нужны только этой роли. Общие скиллы лежат в `shared/`, чтобы не дублировать их по ролям.

```text
agents/
  planner/
    role.md
    skills/ plan-change, roadmap, grilling, task-authoring
  author/
    role.md
    skills/ author
  reviewer/
    role.md
    skills/ review
  fixer/
    role.md
    skills/ fix
  shared/
    skills/ visual-proof, pr-review, pr-fix
  rules/      пайплайн, кондуктор, git, GitHub и стиль
  harness/    примеры запуска: Orca, Claude Code, Codex, OpenCode
  roadmap.md  карта MVP
  *.py        conductor.py, task.py, pr_guard.py, ...
```

Переходы между ролями делает кондуктор `agents/conductor.py` — это не роль, а обычный Python-процесс. Он читает GitHub, ставит claim, запускает harness-воркера и записывает результат. Детали — `agents/rules/conductor.md`.

## Вход в роль

1. Кондуктор запускает роль и передаёт job-файл: `role`, `issue`, `pr`, `base`, `note`.
2. Прочитай свой `agents/<role>/role.md`, `agents/rules/agent-pipeline.md` и скиллы из `agents/<role>/skills/` и `agents/shared/skills/`.
3. Проверь вход из раздела «Вход».
4. Не хватает данных — напиши в issue/PR и заверши сессию.
5. Всё есть — сделай один переход и заверши сессию.

## Роли

- [planner/role.md](planner/role.md) — запрос человека → grilling → задачи.
- [author/role.md](author/role.md) — issue → тесты → код → PR.
- [reviewer/role.md](reviewer/role.md) — чистое ревью PR.
- [fixer/role.md](fixer/role.md) — валидация замечаний и исправления.

## Общие скиллы

- [visual-proof](shared/skills/visual-proof/SKILL.md) — визуальная приёмка.
- [pr-review](shared/skills/pr-review/SKILL.md) — diff, inline-треды и вердикты.
- [pr-fix](shared/skills/pr-fix/SKILL.md) — реакции на замечания и исправления.

Один агент не совмещает роли в одном PR.
