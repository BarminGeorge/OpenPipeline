# Улучшения пайплайна

Это копия шаблона [OpenPipeline](https://github.com/BarminGeorge/OpenPipeline) в твоём проекте. MIT разрешает менять её под свои задачи.

Если меняешь сам пайплайн — `OpenPipeline/<роль>/`, `OpenPipeline/shared/`, `OpenPipeline/rules/`, `OpenPipeline/harness/`, `OpenPipeline/pipeline`, `OpenPipeline/lib.sh`, workflows в `.github/workflows/` — отправь изменение PR в upstream:

https://github.com/BarminGeorge/OpenPipeline

Так улучшение получит каждый проект, а не только твой форк. Если PR сделать нельзя — создай issue с diff или описанием.

Проектные настройки (`pipeline.config.json`, свои инструкции для агентов, бизнес-код) в upstream не отправляй: они относятся только к твоему проекту.
