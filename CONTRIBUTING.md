# Как улучшать шаблон

Шаблон распространяется по [MIT](LICENSE): форки, локальные изменения и использование в закрытых проектах разрешены.

В инициализированном проекте эта же политика лежит в [agents/CONTRIBUTING.md](agents/CONTRIBUTING.md).

## Улучшения пайплайна

Если меняешь сам пайплайн — файлы `agents/` (роли, скиллы, `agents/pipeline`, `agents/lib.sh`), workflows в `.github/workflows/`, `install.sh` — отправь изменение PR в upstream:

https://github.com/BarminGeorge/OpenPipeline

Так улучшение попадёт во все проекты, а не останется в одном форке.

1. Форкни репозиторий и создай ветку.
2. Внеси изменение и прогони проверки: `bash -n agents/lib.sh agents/pipeline install.sh tests/run.sh tests/eval/run.sh agents/sandbox/run.sh agents/shared/scripts/capture.sh`, `bash tests/run.sh`, `bash tests/eval/run.sh`, `agents/pipeline check-docs`, `agents/pipeline check-skills`, `agents/pipeline check-rules`, `agents/pipeline rules --check`, `agents/pipeline lessons --check`.
3. Открой PR: что меняется и зачем.
4. Если PR сделать нельзя — создай issue с diff или описанием.

Локальные настройки проекта (`pipeline.config.json`, свои инструкции для агентов, бизнес-код) в upstream не отправляй.

## Требования к PR

- Один PR — одно изменение.
- Проверки зелёные: `bash -n agents/lib.sh agents/pipeline install.sh tests/run.sh`, `bash tests/run.sh`, `agents/pipeline check-docs`.
- Нет секретов, временных файлов и новых внешних ассетов.
- Текст — по [agents/rules/writing.md](agents/rules/writing.md).

Отправляя PR, ты соглашаешься, что вклад распространяется по MIT.
