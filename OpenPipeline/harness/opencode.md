# OpenCode

Конфиг `OpenPipeline/harness/runtime/opencode.jsonc` задаёт модели, роли и
права записи. Из корня проекта передай путь к нему через `OPENCODE_CONFIG`.

```bash
export OPENCODE_CONFIG=OpenPipeline/harness/runtime/opencode.jsonc
opencode run --standalone --agent author "issue: #12. Выполни OpenPipeline/pipeline brief 12 --role author и сделай переход."
opencode run --standalone --agent reviewer "Выполни OpenPipeline/pipeline brief 12 --role reviewer и сделай ревью."
```

В OpenCode 2 флаг `--standalone` завершает временный сервер вместе с командой.
Панель использует этот режим для списка моделей и запуска инициализатора.

`reviewer`, `planner` и `escalator` объявлены с `permissions: edit=deny`, поэтому
физически не могут править файлы. `author`, `fixer` и `finalizer` пишут код.

## Модели по ролям

Установщик переносит блок `models` из `pipeline.config.json` в `model` агентов
`opencode.jsonc` для ролей с `"harness": "opencode"`, а `default` — в модель
проекта. Значение `model` — id модели OpenCode в формате `provider/model`.
Строка вместо объекта считается моделью OpenCode; пустое или отсутствующее поле
оставляет агенту модель по умолчанию.

```jsonc
"models": {
  "default": { "harness": "opencode", "model": "opencode-go/deepseek-v4.1-flash" },
  "planner": { "harness": "codex", "model": "gpt-6.3-astra" },
  "docs": { "harness": "codex", "model": "gpt-6.3-astra" },
  "visual": { "harness": "codex", "model": "gpt-6.3-astra" },
  "author": { "harness": "opencode", "model": "opencode-go/deepseek-v4.1-flash" },
  "reviewer": { "harness": "opencode", "model": "opencode-go/deepseek-v4.1-flash" },
  "fixer": { "harness": "opencode", "model": "opencode-go/deepseek-v4.1-flash" },
  "finalizer": { "harness": "opencode", "model": "opencode-go/deepseek-v4.1-flash" },
  "escalator": { "harness": "opencode", "model": "opencode-go/deepseek-v4.1-flash" }
}
```

`docs` задаёт модель агента `author-docs` (issue type `Docs`), `visual` — агента
`author-visual` (issue type `Visual`); это тот же `author`, но для
соответствующего типа задачи. Если ключ не задан, используется `author`, затем
`default`. Остальные типы задач идут в `author`.
Роль с `"harness": "codex"` Orca router запускает командой `codex exec` с
моделью из конфига (например, `gpt-6.3-astra` доступна в Codex, а не через
провайдера OpenCode). Роль с `harness: opencode` router запускает субагентом
OpenCode через инструмент `subagent`, и модель берётся из `opencode.jsonc`, а не
из модели самого роутера. Если в `models` есть Codex-роли, установщик также
создаёт `.codex/`.

Открой исходный `SKILL.md` по пути из брифа роли.

Для headless-запуска не нужен `.gigatool/gigatool.json` с глобальными
разрешениями: ограничения живут в `opencode.jsonc` на уровне агента. Токены
передавай через окружение `GH_TOKEN`; домашний каталог и секреты —
[sandbox.md](sandbox.md).
