---
name: rust-style
description: "Используй, когда задача затрагивает Rust, Cargo или API crate. Не используй, когда меняется только обычная документация."
---

1. Открой `OpenPipeline/lint.project.md` и гайд crate до правок. Для Google или при отсутствии отдельного стандарта возьми [памятку Google Rust](references/google.md). На ревью применяй правила из базовой ветки, чтобы оценить их изменение отдельно.
2. Проверь edition, MSRV, feature-флаги и соседние API. При изменении API проверь вызывающий код, ошибки и совместимость. Для Rustdoc и примеров открой [write-docs](../write-docs/SKILL.md).
3. Запусти настроенный `bash OpenPipeline/pipeline lint` и тесты нужных crate и features. Для Rustdoc-примеров используй `cargo test --doc`. При ревью сверяй diff и CI.

## Когда не использовать

Документацию без Rust-примеров ведёт `write-docs`. Стандарт и инструменты настраиваются по [правилам линтеров](../../../lint/setup.md).
