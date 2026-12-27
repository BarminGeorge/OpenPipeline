# Как улучшать шаблон

Шаблон распространяется по [MIT](LICENSE): форки, локальные изменения и использование в закрытых проектах разрешены.

В инициализированном проекте эта же политика лежит в [OpenPipeline/CONTRIBUTING.md](OpenPipeline/CONTRIBUTING.md).

## Улучшения пайплайна

Если меняешь сам пайплайн — файлы `OpenPipeline/` (роли, скиллы, `OpenPipeline/pipeline`, `OpenPipeline/lib.sh`), workflows в `.github/workflows/`, `install.sh` — отправь изменение PR в upstream:

https://github.com/BarminGeorge/OpenPipeline

Так улучшение попадёт во все проекты, а не останется в одном форке.

1. Форкни репозиторий и создай ветку.
2. Внеси изменение и прогони проверки: `bash -n OpenPipeline/lib.sh OpenPipeline/pipeline install.sh tests/run.sh tests/eval/run.sh OpenPipeline/sandbox/run.sh OpenPipeline/shared/scripts/capture.sh`, `bash tests/run.sh`, `bash tests/eval/run.sh`, `OpenPipeline/pipeline check-docs`, `OpenPipeline/pipeline check-skills`, `OpenPipeline/pipeline check-rules`, `OpenPipeline/pipeline rules --check`, `OpenPipeline/pipeline lessons --check`.
3. Открой PR: что меняется и зачем.
4. Если PR сделать нельзя — создай issue с diff или описанием.

Локальные настройки проекта (`pipeline.config.json`, свои инструкции для агентов, бизнес-код) в upstream не отправляй.

## Требования к PR

- Один PR — одно изменение.
- Проверки зелёные: `bash -n OpenPipeline/lib.sh OpenPipeline/pipeline install.sh tests/run.sh`, `bash tests/run.sh`, `OpenPipeline/pipeline check-docs`.
- Нет секретов, временных файлов и новых внешних ассетов.
- Текст — по [OpenPipeline/rules/writing.md](OpenPipeline/rules/writing.md).

Отправляя PR, ты соглашаешься, что вклад распространяется по MIT.
