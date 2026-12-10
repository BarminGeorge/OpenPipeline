# Как улучшать шаблон

Шаблон распространяется по [MIT](LICENSE): форки, локальные изменения и использование в закрытых проектах разрешены.

В инициализированном проекте эта же политика лежит в [agents/CONTRIBUTING.md](agents/CONTRIBUTING.md).

## Улучшения пайплайна

Если меняешь сам пайплайн — файлы `agents/` (роли, скиллы, `task.py`, `merge.py`, `epic_watch.py`), workflows в `.github/workflows/`, `install.py` — отправь изменение PR в upstream:

https://github.com/BarminGeorge/OpenPipeline

Так улучшение попадёт во все проекты, а не останется в одном форке.

1. Форкни репозиторий и создай ветку.
2. Внеси изменение и прогони проверки: `python -m compileall -q agents tests`, `python -m unittest discover -s tests`, `python agents/check_docs.py`.
3. Открой PR: что меняется и зачем.
4. Если PR сделать нельзя — создай issue с diff или описанием.

Локальные настройки проекта (`pipeline.config.json`, раздел «Проект» в `AGENTS.md`, бизнес-код) в upstream не отправляй.

## Требования к PR

- Один PR — одно изменение.
- Проверки зелёные: `python -m compileall -q agents tests`, `python -m unittest discover -s tests`, `python agents/check_docs.py`.
- Нет секретов, временных файлов и новых внешних ассетов.
- Текст — по [agents/rules/writing.md](agents/rules/writing.md).

Отправляя PR, ты соглашаешься, что вклад распространяется по MIT.
