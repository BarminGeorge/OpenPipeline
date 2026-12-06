# {{PROJECT_NAME}}

Шаблон пайплайна для агентов. Заполни раздел «Проект» под свой репозиторий.

## Проект

- Стек: <язык, фреймворк, менеджер пакетов>.
- Запуск: <команда запуска>.
- Тесты: <команда тестов>.
- Проверки: `make check` — добавь в `Makefile` свои fmt/lint/test перед Python-проверками.
- Настройки пайплайна: `pipeline.config.json` (проект, человек, ветка, зоны, защищённые пути, source/asset-пути).

## Агент

- Роль на сессию задаёт первое сообщение человека: `роль: <orchestrator|dispatcher|author|reviewer|fixer>`. Прочитай `agents/roles/<роль>.md` и `docs/rules/agent-pipeline.md` и работай по ним.
- Без роли новый запрос на изменение проекта — это задача: работай как `orchestrator` (skill `plan-change`) и создавай issues. Не пиши код, не коммить и не пушь; исполнение идёт через `dispatcher` на эпик → author/reviewer/fixer, а человек получает задачу assignee. Вопрос или объяснение — отвечай сразу.
- Роли: [agents/roles/README.md](agents/roles/README.md)
- Эпики и задачи: [.opencode/skills/task-authoring/SKILL.md](.opencode/skills/task-authoring/SKILL.md)
- Визуальная приёмка: [.opencode/skills/visual-proof/SKILL.md](.opencode/skills/visual-proof/SKILL.md)
- Пайплайн: [docs/rules/agent-pipeline.md](docs/rules/agent-pipeline.md)
- Git: [docs/rules/git.md](docs/rules/git.md)
- Все документы: [docs/README.md](docs/README.md)
