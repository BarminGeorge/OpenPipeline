# {{PROJECT_NAME}}

Шаблон пайплайна для агентов. Заполни раздел «Проект» под свой репозиторий.

## Проект

- Стек: <язык, фреймворк, менеджер пакетов>.
- Запуск: <команда запуска>.
- Тесты: <команда тестов>.
- Проверки: `make check` — добавь в `Makefile` свои fmt/lint/test перед Python-проверками.
- Настройки пайплайна: `pipeline.config.json` (проект, человек, ветка, зоны, защищённые пути, source/asset-пути, reviewed-ассеты).

## Агент

- Роль на сессию задаёт первое сообщение человека: `роль: <planner|dispatcher|author|reviewer|fixer>`. Прочитай `agents/roles/<роль>.md` и `docs/rules/agent-pipeline.md` и работай по ним.
- Без роли новый запрос на изменение проекта — это задача: работай как `planner` (skill `plan-change`) и создавай issues. Не пиши код, не коммить и не пушь; исполнение идёт через `dispatcher` на эпик → author/reviewer/fixer, а человек получает задачу assignee. Вопрос или объяснение — отвечай сразу.
- Отклонённый финальный PR эпика не закрывается: оставь review в PR и запусти `/rework <эпик>` — `dispatcher` покажет план переделки и сделает её в том же PR.
- Роли: [agents/roles/README.md](agents/roles/README.md)
- Эпики и задачи: [.opencode/skills/task-authoring/SKILL.md](.opencode/skills/task-authoring/SKILL.md)
- Визуальная приёмка: [.opencode/skills/visual-proof/SKILL.md](.opencode/skills/visual-proof/SKILL.md)
- Пайплайн: [docs/rules/agent-pipeline.md](docs/rules/agent-pipeline.md)
- Метки и заголовки: [docs/rules/github.md](docs/rules/github.md)
- Git: [docs/rules/git.md](docs/rules/git.md)
- Все документы: [docs/README.md](docs/README.md)

## Инварианты

- Секреты, архивы, скриншоты и прочие новые внешние ассеты не коммитятся; `PR guard` блокирует их. Исключение — пути из `reviewed_assets` в `pipeline.config.json` (ассеты, которые генерирует ваш пайплайн).
- `make check` зелёный до PR; `Visual proof` воспроизводится либо `none` законен.
- Формат коммитов, ветки и merge — `docs/rules/git.md`.
