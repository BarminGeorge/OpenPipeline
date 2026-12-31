# Настройка OpenPipeline

Начни с `openpipeline init` в папке проекта. [Инициализатор](initializer/role.md) проверит зависимости и откроет мастер выбора harness и модели. Для обновления состояния и сравнения с main выполни `openpipeline status`, для установки новой версии — `openpipeline update`.

Из локальной копии шаблона запусти `bash install.sh --target ../my-project`. Мастер берёт имя из папки, логин из GitHub CLI, ветку из `origin/HEAD`, GitHub или текущего Git-репозитория. Существующие настройки проекта сохраняются. Для установки без вопросов используй `--non-interactive`.

```bash
bash install.sh --target ../my-project --non-interactive --human octocat --harness codex --checks local
```

Для проекта, где пайплайн уже установлен, запускай команды из корня проекта.

| Команда после `bash OpenPipeline/pipeline` | Что делает |
|---|---|
| `setup` | Открывает мастер. Подключение [Orca](harness/orca.md) можно пропустить |
| `setup --harness claude --checks self-hosted` | Добавляет адаптер и сохраняет выбранный режим |
| `setup --check --json` | Диагностика проекта без изменения настроек |
| `setup --html --detect` | Заполняет недостающие настройки и обновляет панель без вопросов |
| `config get checks.mode` | Показывает режим из `OpenPipeline/pipeline.config.json` |
| `config set checks.runner_labels '["self-hosted","linux"]'` | Записывает JSON-массив |
| `lint plan` | Показывает агенту инструкцию настройки и обнаруженные признаки стека |
| `lint` | Запускает те же проверки стиля, что и job `check` в шаблоне CI |
| `setup --html` | Обновляет офлайн-панель `OpenPipeline/setup.html` |
| `update` | Обновляет файлы шаблона с учётом `OpenPipeline/.managed` |

Если нужен HTML-отчёт, команда `setup --html` соберёт его отдельно. Заметки хранятся в браузере. При обновлении локальные правки страницы сохраняются. Команда `setup --html --force` заменяет отчёт, а `setup --html --out preview.html` создаёт отдельную копию.

Режимы `github`, `self-hosted` и `local` сохраняются в `checks.mode`. Выбор режима сам по себе не меняет workflows и не публикует результаты. Для диагностики недоступные проверки отмечены отдельно. Ошибки обязательных инструментов и обнаруженные проблемы дают ненулевой код выхода. GitHub Project можно включить в меню `p init` или заполнить `.github/project.json` по примеру `.github/project.json.example`.

## Проверки стиля проекта

При `p init` укажи ссылки в пункте **Гайды стиля** или передай их в чате инициализатора. По умолчанию агент ищет гайды Google. Для [Rust](lint/rust-google/README.md) и [TypeScript](lint/typescript-google/README.md) есть готовые настройки. Для других стеков агент подключает подходящие инструменты проекта по [инструкции настройки](lint/setup.md).

В уже установленном проекте передай агенту результат `p lint plan` или попроси его запустить команду. Чтобы сохранить свои ссылки, выполни `p config set lint.guides '["https://example.org/style"]'`. Настройки линтеров, проектный Bash-скрипт и правила ревью хранятся вместе с кодом. В проекте со своим workflow агент подключает `bash OpenPipeline/pipeline lint` к существующей проверке.

## Роли и папки

Пайплайн разложен по ролям. В папке роли — её `role.md` и скиллы, которые нужны только этой роли. Общие скиллы лежат в `shared/`, чтобы не дублировать их по ролям.

```text
OpenPipeline/
  initializer/ role.md, первый запуск, зависимости и обновления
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

Запусти `OpenPipeline/pipeline brief <N> --role <role>`, открой файлы из брифа и выполни один переход. При блокировке передай причину через `human` или `fail` и заверши сессию.

## Роли

- [planner/role.md](planner/role.md) — отдельные задачи «карта» (`roadmap`) и «эпик» (`plan-epic`); rework по `state:rework`.
- [author/role.md](author/role.md) — issue → тесты → код → PR.
- [reviewer/role.md](reviewer/role.md) — чистое ревью PR.
- [fixer/role.md](fixer/role.md) — валидация замечаний и исправления.
- [finalizer/role.md](finalizer/role.md) — финальный PR эпика и пруф.
- [escalator/role.md](escalator/role.md) — объяснение человеку после трёх раундов.

## Общие скиллы

- [rust-style](shared/skills/rust-style/SKILL.md) — правила Rust для проектирования, реализации и ревью.
- [write-docs](shared/skills/write-docs/SKILL.md) — инструкции, справка API, примеры и их проверка.
- [Типы задач и доказательства](rules/task-evidence.md) — формы issue, заголовки PR и критерии приёмки.
- [visual-proof](shared/skills/visual-proof/SKILL.md) — сборка markdown и запись артефактов.
- [pr-review](shared/skills/pr-review/SKILL.md) — diff, inline-треды и вердикты.
- [pr-fix](shared/skills/pr-fix/SKILL.md) — реакции на замечания и исправления.

Один агент не совмещает роли в одном PR. Скиллы — процедуры; роль называет нужный, а способ загрузки зависит от harness: нативный `skill`-инструмент или обычное чтение `SKILL.md` (см. [harness/opencode.md](harness/opencode.md)).
