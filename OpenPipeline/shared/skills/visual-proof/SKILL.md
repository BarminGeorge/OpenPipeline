---
name: visual-proof
description: "Используй, когда нужно записать артефакт или собрать markdown-доказательство. Не используй, когда человек ещё выбирает направление."
---

1. Возьми [ожидаемый артефакт по типу задачи](../../../rules/task-evidence.md). Покажи состояние скриншотом, использование видео, сложный сценарий при необходимости trace. Для схемы используй Mermaid, для текста — отрендеренный документ, для API или CLI — результат воспроизводимого сценария.
2. Запиши артефакт на итоговом SHA. `OpenPipeline/pipeline attach --file <путь>` возвращает URL для «Доказательства» и хранит файл вне diff.

```bash
OpenPipeline/shared/scripts/capture.sh --mode video --url http://localhost:3000 --out demo.webm
url=$(OpenPipeline/pipeline attach --file demo.webm)
OpenPipeline/pipeline proof --issue <N> --base origin/<base> --video "demo=$url" --verify <лог>
```

3. Если нужен markdown-отчёт, передай `proof` нужные флаги: `--shot before=<URL>`, `--shot after=<URL>`, `--trace <URL>`, `--mermaid arch=<файл>`. По умолчанию отчёт лежит в `${TMPDIR:-/tmp}/{{TEMP_SLUG}}/proof/<N>.md`. Ссылайся на файлы по SHA. При повторном прогоне обнови существующий комментарий, чтобы в PR оставался один отчёт.

## Когда не использовать

Для нерешённого дизайна открой [согласование направления](../../../author/skills/author/playbooks/design-direction.md). В старом `Visual proof` используй `none` с причиной, только если результат показать нельзя и пути не требуют доказательства. `covered by epic #N` допустим для связанного эпика по старому контракту.
