# {{PROJECT_NAME}}

Шаблон пайплайна для агентов. Заполни раздел «Проект» под свой репозиторий.

## Проект

- Стек: <язык, фреймворк, менеджер пакетов>.
- Запуск: <команда запуска>.
- Тесты: <команда тестов>.
- Проверки: `make check` — добавь в `Makefile` свои fmt/lint/test перед Python-проверками.
- Настройки пайплайна: `pipeline.config.json` (проект, человек, ветка, зоны, защищённые пути, source/asset-пути, reviewed-ассеты).

## Агент

- Роль на сессию задаёт job-файл от кондуктора: `role`, `issue`, `pr`, `base`, `note`. Прочитай `agents/<role>/role.md`, `agents/rules/agent-pipeline.md` и скиллы из `agents/<role>/skills/` и `agents/shared/skills/`, сделай один переход и заверши сессию.
- Не ищи работу сам и не запускай другие роли: переходами владеет кондуктор `agents/conductor.py`. Harness-примеры — `agents/harness/`.
- Без job новый запрос на изменение проекта — это задача: работай как `planner` (skill `plan-change`) и создавай issues. Не пиши код, не коммить и не пушь; исполнение идёт через кондуктор → author/reviewer/fixer, а человек получает задачу assignee. Вопрос или объяснение — отвечай сразу.
- Отклонённый финальный PR эпика не закрывается: оставь review в PR. Кондуктор запустит `planner` в rework, и переделка пойдёт в том же PR.
- Роли: [agents/README.md](agents/README.md)
- Эпики и задачи: [agents/planner/skills/task-authoring/SKILL.md](agents/planner/skills/task-authoring/SKILL.md)
- Визуальная приёмка: [agents/shared/skills/visual-proof/SKILL.md](agents/shared/skills/visual-proof/SKILL.md)
- Пайплайн: [agents/rules/agent-pipeline.md](agents/rules/agent-pipeline.md)
- Кондуктор: [agents/rules/conductor.md](agents/rules/conductor.md)
- Harness: [agents/harness/README.md](agents/harness/README.md)
- Метки и заголовки: [agents/rules/github.md](agents/rules/github.md)
- Git: [agents/rules/git.md](agents/rules/git.md)
- Все документы: [agents/rules/README.md](agents/rules/README.md)
- Улучшения пайплайна: [agents/CONTRIBUTING.md](agents/CONTRIBUTING.md)

## Инварианты

- Секреты, архивы, скриншоты и прочие новые внешние ассеты не коммитятся; `PR guard` блокирует их. Исключение — пути из `reviewed_assets` в `pipeline.config.json` (ассеты, которые генерирует ваш пайплайн).
- `make check` зелёный до PR; `Visual proof` воспроизводится либо `none` законен.
- Формат коммитов, ветки и merge — `agents/rules/git.md`.
