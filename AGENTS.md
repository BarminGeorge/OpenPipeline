# {{PROJECT_NAME}}

Шаблон пайплайна для агентов. Заполни раздел «Проект» под свой репозиторий.

## Проект

- Стек: <язык, фреймворк, менеджер пакетов>.
- Запуск: <команда запуска>.
- Тесты: <команда тестов>.
- Проверки: `python -m compileall -q agents`, тесты проекта, `python agents/check_docs.py`; добавь свои fmt/lint/test перед этими командами.
- Настройки пайплайна: `pipeline.config.json` (проект, человек, ветка, зоны, защищённые пути, source/asset-пути, reviewed-ассеты).

## Агент

- Роль на сессию задаёт событие GitHub: метка `state:*` на issue/PR. Прочитай `agents/<role>/role.md` и `agents/rules/agent-pipeline.md`; `role.md` назовёт нужный skill и остальные правила. Сделай один переход, поставь следующий `state:*` и заверши сессию.
- Не ищи работу сам и не запускай другие роли: переходы делают события и метки. Следующий бот запустится по метке. Harness-примеры — `agents/harness/`.
- Без события запрос человека — это задача `planner`. Две разные задачи, каждую человек запускает отдельно: skill `roadmap` — карта на GitHub: пустые эпики, Project и milestone MVP; skill `plan-epic` — grilling, подробный контракт одного эпика и его задачи. Planner не строит карту попутно с планированием эпика. Планирование создаёт issues, но не пишет код, не коммитит и не пушит; исполнение идёт через `state:ready` → author/reviewer/fixer, а человек получает задачу assignee. Вопрос или объяснение — отвечай сразу.
- Отклонённый финальный PR эпика не закрывается: оставь review в PR и поставь эпику `state:rework` — planner переделает в том же PR.
- Роли: [agents/README.md](agents/README.md)
- Эпики и задачи: [agents/planner/skills/task-authoring/SKILL.md](agents/planner/skills/task-authoring/SKILL.md)
- Визуальная приёмка: [agents/shared/skills/visual-proof/SKILL.md](agents/shared/skills/visual-proof/SKILL.md)
- Пайплайн: [agents/rules/agent-pipeline.md](agents/rules/agent-pipeline.md)
- События и метки: [agents/rules/events.md](agents/rules/events.md)
- Harness: [agents/harness/README.md](agents/harness/README.md)
- Метки и заголовки: [agents/rules/github.md](agents/rules/github.md)
- Git: [agents/rules/git.md](agents/rules/git.md)
- Все документы: [agents/rules/README.md](agents/rules/README.md)
- Улучшения пайплайна: [agents/CONTRIBUTING.md](agents/CONTRIBUTING.md)

## Инварианты

- Секреты, архивы, скриншоты и прочие новые внешние ассеты не коммитятся; `PR guard` блокирует их. Исключение — пути из `reviewed_assets` в `pipeline.config.json` (ассеты, которые генерирует ваш пайплайн).
- Проверки из раздела «Проект» зелёные до PR; `Visual proof` воспроизводится либо `none` законен.
- Формат коммитов, ветки и merge — `agents/rules/git.md`: единственная точка входа, указывает на `git.default.md` или `git.project.md`.
