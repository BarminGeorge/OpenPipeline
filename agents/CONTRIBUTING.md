# Улучшения пайплайна

Это копия шаблона [agent-pipeline-template](https://github.com/BarminGeorge/agent-pipeline-template) в твоём проекте. MIT разрешает менять её под свои задачи.

Если меняешь сам пайплайн — `agents/<роль>/`, `agents/shared/`, `agents/rules/`, `agents/*.py`, workflows в `.github/workflows/`, `opencode.jsonc`, `Makefile` — отправь изменение PR в upstream:

https://github.com/BarminGeorge/agent-pipeline-template

Так улучшение получит каждый проект, а не только твой форк. Если PR сделать нельзя — создай issue с diff или описанием.

Проектные настройки (`pipeline.config.json`, раздел «Проект» в `AGENTS.md`, бизнес-код) в upstream не отправляй: они относятся только к твоему проекту.
