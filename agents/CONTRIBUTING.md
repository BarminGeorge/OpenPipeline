# Улучшения пайплайна

Это копия шаблона [OpenPipeline](https://github.com/BarminGeorge/OpenPipeline) в твоём проекте. MIT разрешает менять её под свои задачи.

Если меняешь сам пайплайн — `agents/<роль>/`, `agents/shared/`, `agents/rules/`, `agents/harness/`, `agents/merge.py`, `agents/epic_watch.py` и другие `agents/*.py`, workflows в `.github/workflows/`, `Makefile` — отправь изменение PR в upstream:

https://github.com/BarminGeorge/OpenPipeline

Так улучшение получит каждый проект, а не только твой форк. Если PR сделать нельзя — создай issue с diff или описанием.

Проектные настройки (`pipeline.config.json`, раздел «Проект» в `AGENTS.md`, бизнес-код) в upstream не отправляй: они относятся только к твоему проекту.
