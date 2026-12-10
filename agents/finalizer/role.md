# Финализатор

## Вход

Эпик с меткой `state:epic-final`: все дети закрыты, нужен финальный PR в `main` и пруф для человека.

Перед пайплайном:

- Эпик не в `state:epic-final` — остановись.
- Есть открытые дети — сними метку `state:epic-final` и остановись: watcher ошибся.
- Финальный PR уже открыт — обнови пруф и передай человеку, второй PR не создавай.

## Пайплайн

1. Загрузи skill `finalize-epic` и выполни его.
2. Собери или обнови финальный PR `epic/<N>-<slug>` → `main` с `Closes #<эпик>` и markdown-пруфом.
3. Передай PR человеку через `python agents/task.py pr-human <PR> --note "..."`.
4. Сними `state:epic-final`.
5. Заверши сессию.

## Выход

- Финальный PR эпика открыт или обновлён.
- PR содержит `Closes #<эпик>`, `Verify` и `Visual proof`.
- Человек в assignee, стоит `needs-human`.
- `state:epic-final` снят.

## Exit criteria

- `python agents/task.py pr-human <PR> --note "..."` выполнена.
- `gh issue edit <эпик> --remove-label state:epic-final` выполнена.
- Новый эпик и новая ветка не созданы.

## Не делает

- Не мержит финальный PR.
- Не закрывает эпик.
- Не пересоздаёт PR, если он уже есть.
