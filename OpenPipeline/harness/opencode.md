# OpenCode

Установка `bash install.sh --target ../my-project` по умолчанию создаёт
`opencode.jsonc`, `.agents/skills/` и `AGENTS.md`. Конфиг задаёт роль и
per-agent запрет записи:

```bash
opencode run --agent author "issue: #12. Загрузи skill author и выполни переход."
opencode run --agent reviewer "OpenPipeline/pipeline brief 12 --role reviewer; сделай ревью."
```

`reviewer`, `planner` и `escalator` объявлены с `permissions: edit=deny`, поэтому
физически не могут править файлы. `author`, `fixer` и `finalizer` пишут код.

Скиллы лежат в `.agents/skills/` — это стандартный каталог, который OpenCode
видит без ручного перечисления. Если нужен только OpenCode, можно оставить
`skills` в конфиге пустым: `.agents/skills` читается нативно.

Для headless-запуска не нужен `.gigatool/gigatool.json` с глобальными
разрешениями: ограничения живут в `opencode.jsonc` на уровне агента. Токены
передавай через окружение `GH_TOKEN`; домашний каталог и секреты —
[sandbox.md](sandbox.md).
