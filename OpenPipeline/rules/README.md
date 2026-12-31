# Правила и документы

## Правила

- [agent-pipeline.md](agent-pipeline.md) — этапы, роли, claim-протокол, эпики и Definition of Done.
- [events.md](events.md) — состояния, переходы, триггеры и лимиты. Блок таблиц генерируется из `state-machine.json`.
- [state-machine.json](state-machine.json) — канон состояний, переходов и триггеров; `OpenPipeline/pipeline rules --check` ловит расхождения.
- [lessons.md](lessons.md) — журнал уроков: повторяющееся замечание, правило и тест.
- [git.md](git.md) — единственная точка входа: указывает на `git.default.md` (шаблон) или `git.project.md` (проект).
- [github.md](github.md) — заголовки, метки, Project, зависимости и подзадачи.
- [writing.md](writing.md) — как писать задачи, PR и отчёты.

## Роли

- [OpenPipeline/README.md](../README.md) — planner, author, reviewer, fixer, finalizer, escalator и их папки.

## Шаблон

- [CONTRIBUTING.md](../CONTRIBUTING.md) — как отправить улучшение пайплайна в upstream.
- [harness/README.md](../harness/README.md) — как запускать роли в разных harness.
- [harness/sandbox.md](../harness/sandbox.md) — контейнер и worktree без домашней папки и секретов.

## Скиллы

- [roadmap](../planner/skills/roadmap/SKILL.md) — отдельная задача «карта»: эпики в Project, волны и milestone MVP.
- [plan-epic](../planner/skills/plan-epic/SKILL.md) — отдельная задача «эпик»: grilling и задачи одного эпика.
- [rework-epic](../planner/skills/rework-epic/SKILL.md) — переделка отклонённого финального PR эпика по `state:rework`.
- [grilling](../planner/skills/grilling/SKILL.md) — интервью с человеком до планирования.
- [task-authoring](../planner/skills/task-authoring/SKILL.md) — эпики и задачи в GitHub Issues.
- [author](../author/skills/author/SKILL.md) — как выполнять issue до PR.
- [review](../reviewer/skills/review/SKILL.md) — как ревьюить PR.
- [fix](../fixer/skills/fix/SKILL.md) — как фиксить замечания.
- [rust-style](../shared/skills/rust-style/SKILL.md) — как применять гайд Rust до правок и на ревью.
- [write-docs](../shared/skills/write-docs/SKILL.md) — как писать и проверять техническую документацию.
- [finalize-epic](../finalizer/skills/finalize-epic/SKILL.md) — финальный PR и пруф эпика.
- [escalate](../escalator/skills/escalate/SKILL.md) — объяснение человеку после трёх раундов.
- [Типы задач и доказательства](task-evidence.md) — формы issue, заголовки PR и критерии приёмки.
- [pr-review](../shared/skills/pr-review/SKILL.md) — diff, inline-треды и вердикты.
- [pr-fix](../shared/skills/pr-fix/SKILL.md) — реакции на замечания и исправления.
