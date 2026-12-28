# Antigravity

Определения агентов и PreToolUse-хук хранятся в `OpenPipeline/harness/runtime/antigravity/`. Подключи их в настройках своего запуска Antigravity.

Для ручного запуска из корня проекта укажи роль и первую команду в промпте.

```text
Ты reviewer в OpenPipeline. Выполни OpenPipeline/pipeline brief 12 --role reviewer.
Прочитай указанные файлы, сделай один переход и заверши сессию.
```

Бриф ссылается на исходные правила и скиллы. Для PreToolUse используется `OpenPipeline/harness/runtime/antigravity/hooks/protect-paths.sh`.
