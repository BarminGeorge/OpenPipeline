# Памятка Google Rust

Сверено 28 декабря 2026 года. Перед решением, которое затрагивает публичный контракт или зависит от исключения, открой соответствующий раздел [Google Rust Style Guide](https://google.github.io/styleguide/rustguide.html).

| Когда | Что проверить |
|---|---|
| Выбираешь границы API | Учитывай различие библиотеки и приложения. По умолчанию следуй публичным соглашениям Rust. [Область правил](https://google.github.io/styleguide/rustguide.html#apply-api-design-rules-in-context) |
| Размещаешь код и импорты | API реализуй в листовых модулях. Импортируй типы по имени, функции вызывай через модуль. Проверяй область импорта traits и исключения для glob. [Организация](https://google.github.io/styleguide/rustguide.html#code-organization) |
| Форматируешь | Используй настройки проекта. Пропуск форматирования допустим для специального выравнивания и генерируемого кода. [Форматирование](https://google.github.io/styleguide/rustguide.html#code-formatting-and-aesthetics) |
| Выбираешь представление данных | Начни с владения и заимствований. Обоснуй глубокий `clone()`, `Rc` или `Arc`. Различай типы через newtype, а поля называй. [Владение](https://google.github.io/styleguide/rustguide.html#ownership-and-borrowing), [типы](https://google.github.io/styleguide/rustguide.html#types) |
| Пишешь сигнатуру | Выбирай срезы и итераторы по потребностям вызывающего кода. Обоснуй `Into`. Для неясного флага выбери enum. Различай `Option` для ожидаемого отсутствия, `Result` для обрабатываемой ошибки и панику для нарушенного инварианта. [Параметры и результаты](https://google.github.io/styleguide/rustguide.html#function-inputs-and-outputs) |
| Расширяешь тип | Проверь стандартные traits, `derive`, выбор generics или `dyn`, суффикс `Ext`, конструкторы и `Default`. [Traits](https://google.github.io/styleguide/rustguide.html#traits), [имена](https://google.github.io/styleguide/rustguide.html#naming) |
| Работаешь с конкурентностью или генерацией | Проверь правила poisoned mutex. Сначала рассмотри обычные конструкции Rust, затем макросы и генерацию. [Конкурентность](https://google.github.io/styleguide/rustguide.html#concurrency), [макросы](https://google.github.io/styleguide/rustguide.html#macros) |
| Меняешь публичный API | Опиши контракт в Rustdoc. Проверь семейства методов, приватность `doc(hidden)`, стабильность `const`, семантику операторов, `non_exhaustive` и `must_use`. [Документация](https://google.github.io/styleguide/rustguide.html#when-and-how-to-write-documentation), [свойства API](https://google.github.io/styleguide/rustguide.html#other-rust-features) |
| Используешь нижнеуровневые возможности | Изолируй обоснованный `unsafe`, задокументируй инварианты в `# Safety` и `SAFETY:`. Проверь запреты на нестабильные возможности и выполнение до `main()`. [Особенности Rust](https://google.github.io/styleguide/rustguide.html#other-rust-features) |
| Пишешь реализацию | Используй сопоставление вместо проверки с последующим `unwrap`. Объясняй неизбежную панику и сложные assertions. Проверь полноту веток enum, вывод типов, простоту итераций, форматирование строк и запрет `catch_unwind`. [Реализация](https://google.github.io/styleguide/rustguide.html#implementation-concerns) |
| Добавляешь тесты | Используй тестовый фреймворк проекта. [Тестирование](https://google.github.io/styleguide/rustguide.html#use-the-right-per-codebase-test-framework) |

Предписания с пометками Chromium, Android или Fuchsia применяй в указанном окружении. Для обычного Cargo-проекта используй его тесты и конфигурацию форматтера. [Профиль OpenPipeline](../../../../lint/rust-google/README.md).
