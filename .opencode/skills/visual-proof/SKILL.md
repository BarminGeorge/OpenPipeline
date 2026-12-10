---
name: visual-proof
description: Собирает визуальную приёмку проекта как GitHub-rendered markdown из issue и diff — mermaid для схем, подсвеченный diff, ссылки на файлы, логи Verify. Use when authoring or reviewing a task's Visual proof, when deciding whether a change has a visible artifact, or when a change has no proof and must be marked `none`.
---

# Visual proof

Доказательство — markdown, который человек читает на GitHub и за секунды понимает, что изменилось. GitHub рендерит текст, `mermaid`-схемы и fenced `diff` с подсветкой. Пруф живёт комментарием к PR или issue.

Каноническое определение живёт здесь. `task-authoring`, роли и шаблоны ссылаются на этот файл.

## Что считается пруфом

| Тип изменения | Что в пруфе |
|---------------|-------------|
| UI | Скриншот реального визуального изменения. Картинку прикрепи к PR, в пруф дай её URL. Если «до» нет — один скриншот, без дубля. |
| Архитектура/рефактор | Mermaid-схема и delta изменённых путей. Не скриншот. |
| Документация | Отрендеренный markdown. |
| Генерация ассета/данных | Ссылка на ассет в репозитории и метаданные. |
| Поведение/логика | Таблица «вход → ожидаемо/фактически» и лог `Verify`. |

Пруф готов, если человек по нему отвечает «да/нет» на каждый пункт `Acceptance criteria`.

## Обязательные правила

- Goal и Acceptance criteria — отрендеренным текстом, не raw.
- Diff — fenced ```` ```diff ````. GitHub подсвечивает.
- Ссылки на файлы репозитория — кликабельные, абсолютный blob URL на commit sha.
- Пустых секций нет. Секция без содержимого не выводится.
- Скриншоты — только для реального визуального изменения. Одинаковые не дублируются.
- Схемы архитектуры — mermaid, не скриншот.
- «Как проверить» вместо «Пересборки». Только команды `Verify`, когда diff меняет код или ассеты. Для docs-only секции нет.
- Текст пруфа — по `docs/rules/writing.md` (ASD-STE100, русская адаптация).

## Когда `none`

`Visual proof: none — <причина>` допустим только если показать реально нечего:

- bump зависимости без изменения поведения;
- комментарий, опечатка, переименование без эффекта;
- CI/конфиг, который не меняет вывод;
- тест на уже покрытое поведение.

`none` **запрещён**, если diff трогает `src/**` или `assets/`, или в `Acceptance` есть наблюдаемое поведение. `PR guard` блокирует `none` на этих путях.

Подзадача эпика вместо своего пруфа пишет `covered by epic #N`.

## Артефакт

- Путь: `$env:TEMP\{{TEMP_SLUG}}\proof\<N>.md`.
- В репозиторий не коммитится. В PR или issue — markdown-комментарий.
- Сборка детерминированная: одинаковый issue, diff и входные файлы дают одинаковый пруф.

## Сборка

```powershell
# Архитектура: mermaid-схема
python tools/proof.py --issue 10 --base origin/main --mermaid arch=docs/design/architecture/layers.mmd

# UI: прикрепи скриншот к PR и передай URL
python tools/proof.py --issue 42 --base origin/main --shot after=https://github.com/.../image.png

# Общий пруф с логом Verify и diff
python tools/proof.py --issue 42 --base origin/main --verify "$env:TEMP\{{TEMP_SLUG}}\verify.txt"
```

Скрипт печатает путь к файлу. Опубликуй пруф комментарием:

```powershell
gh pr comment <PR> --body-file "$env:TEMP\{{TEMP_SLUG}}\proof\<N>.md"
```

## Для ролей

- Автор собирает markdown, публикует его в PR и кладёт ссылку на комментарий. Если показать нечего — `none` с честной причиной.
- Ревьюер пересобирает пруф или проверяет, что `none` законен. `none` на `src/**` — `review: changes`.
- Человек смотрит пруф у прямых `visual`-задач и у эпиков. Подзадачи эпика мержит `dispatcher`.
