# Роли и папки

Пайплайн разложен по ролям. В папке роли — её `role.md` и скиллы, которые нужны только этой роли. Общие скиллы лежат в `shared/`, чтобы не дублировать их по ролям.

```text
agents/
  planner/
    role.md
    skills/ plan-change, roadmap, grilling, task-authoring
  dispatcher/
    role.md
    skills/ execute-tasks, dispatch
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
  rules/
  commands/
  roadmap.md
  *.py
```

Роль запускается агентом `<role>` из `opencode.jsonc`: его system — `agents/<role>/role.md`, сессия стартует пустой.

## Вход в роль

1. Роль задаёт первое сообщение: `роль: <name>`; её также можно выбрать агентом `<role>` из `opencode.jsonc`.
2. Прочитай свой `agents/<role>/role.md`.
3. Проверь вход из раздела «Вход».
4. Не хватает данных — попроси явно и не начинай пайплайн.
5. Всё есть — начинай с первого шага.

## Роли

- [planner/role.md](planner/role.md) — запрос человека → grilling → задачи.
- [dispatcher/role.md](dispatcher/role.md) — эпик → дети → author → reviewer → fixer → человек.
- [author/role.md](author/role.md) — issue → тесты → код → PR.
- [reviewer/role.md](reviewer/role.md) — чистое ревью PR.
- [fixer/role.md](fixer/role.md) — валидация замечаний и исправления.

## Общие скиллы

- [visual-proof](shared/skills/visual-proof/SKILL.md) — визуальная приёмка.
- [pr-review](shared/skills/pr-review/SKILL.md) — diff, inline-треды и вердикты.
- [pr-fix](shared/skills/pr-fix/SKILL.md) — реакции на замечания и исправления.

Один агент не совмещает роли в одном PR.
