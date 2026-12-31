---
name: visual-proof
description: "Собирает визуальную приёмку как GitHub-rendered markdown: скриншоты before/after, видео, trace, mermaid, diff и лог `Verify`. Используй, когда автору или finalizer нужно доказать видимое изменение. Не используй, когда показать нечего: поставь `none` с причиной; для проверки вкуса и направления."
---

# Visual proof

Пруф — markdown, по которому человек на GitHub за секунды понимает, что изменилось. GitHub рендерит текст, `mermaid` и fenced `diff`; пруф живёт комментарием к PR или issue. Обязательные доказательства для каждого типа задачи задают [правила приёмки](../../../rules/task-evidence.md). Здесь описаны носители и сборка markdown.

## Носители для пруфа

| Тип изменения | Что в пруфе |
|---------------|-------------|
| UI, статичное состояние | Скриншот реального изменения; URL в пруфе. Если «до» нет — один скриншот. |
| UI, движение или сценарий | Видео или GIF: анимация, переход, drag, несколько шагов, тайминг. Прикрепи к PR и дай URL. |
| UI, сложный сценарий | Trace и видео/GIF: состояния, ошибки, сеть, шаги. Trace приложи файлом. |
| CLI, API, логика | Таблица «вход → ожидаемо/фактически» и лог `Verify`. |
| Данные и ассеты | Ссылка на артефакт в репозитории и метаданные. |
| Архитектура/рефактор | Mermaid-схема и delta изменённых путей; не скриншот. |
| Документация | Отрендеренный markdown или diff. |
| Нет видимого изменения | `none — <причина>`, только если показать нечего. |

Пруф готов, если человек отвечает «да/нет» на каждый пункт `Acceptance criteria`.

## Кто проверяет

Агент проверяет механику: состав, состояния (hover, focus, disabled, empty, error, loading), ширины, обрезку, токены, reduced-motion. Человек проверяет направление и вкус: «так/не так», композицию, бренд. Когда требуется решение о направлении, используй [согласование направления](../../../author/skills/author/playbooks/design-direction.md).

## Правила

- Goal и Acceptance criteria — отрендеренным текстом, не raw.
- Diff — fenced ```` ```diff ```` с подсветкой GitHub.
- Ссылки на файлы — кликабельные, абсолютный blob URL на commit sha.
- Пустых секций нет.
- «Как проверить» вместо «Пересборки»: команды `Verify` только если diff меняет код или ассеты. Для docs-only секции нет.
- Текст — по `OpenPipeline/rules/writing.md`.

## Совместимость с полем Visual proof

`Visual proof: none — <причина>` допустим, если показать реально нечего:

- bump зависимости без изменения поведения;
- комментарий, опечатка, переименование без эффекта;
- CI/конфиг, который не меняет вывод;
- тест на уже покрытое поведение.

`none` **запрещён**, если diff трогает `src/**` или `assets/`, или в `Acceptance` есть наблюдаемое поведение. `PR guard` блокирует `none` на этих путях. Подзадача эпика вместо своего пруфа пишет `covered by epic #N`.

## Артефакт

Путь — `${TMPDIR:-/tmp}/{{TEMP_SLUG}}/proof/<N>.md`; в репозиторий не коммитится, в PR или issue — markdown-комментарий. Одинаковые issue, diff и входные файлы дают одинаковый пруф.

## Сборка

Стандартный `gh` не умеет `--attach`. Локальный файл загружает
`OpenPipeline/pipeline attach --file <путь>`: команда кладёт его в ветку
`<temp_slug>-assets` и печатает raw URL. Вставь этот URL в markdown-пруф.

```bash
# Архитектура: mermaid-схема
OpenPipeline/pipeline proof --issue 10 --base origin/main --mermaid arch=docs/architecture.mmd

# UI: пара before/after и trace; сначала загрузи файлы, потом собери пруф
OpenPipeline/shared/scripts/capture.sh --mode shot --url http://localhost:3000 --out before.png
OpenPipeline/shared/scripts/capture.sh --mode shot --url http://localhost:3000 --full-page --out after.png
OpenPipeline/shared/scripts/capture.sh --mode trace --url http://localhost:3000 --out trace.zip
before_url=$(OpenPipeline/pipeline attach --file before.png)
after_url=$(OpenPipeline/pipeline attach --file after.png)
trace_url=$(OpenPipeline/pipeline attach --file trace.zip)
OpenPipeline/pipeline proof --issue 42 --base origin/main \
  --shot "before=$before_url" --shot "after=$after_url" --trace "$trace_url" \
  --out "${TMPDIR:-/tmp}/{{TEMP_SLUG}}/proof/42.md"

# UI с движением: видео или GIF вместо набора скриншотов
mkdir -p "${TMPDIR:-/tmp}/{{TEMP_SLUG}}/proof"
OpenPipeline/shared/scripts/capture.sh --mode video --url http://localhost:3000 --out demo.webm
video_url=$(OpenPipeline/pipeline attach --file demo.webm)
OpenPipeline/pipeline proof --issue 42 --base origin/main --video "after=$video_url" \
  --out "${TMPDIR:-/tmp}/{{TEMP_SLUG}}/proof/42.md"

# Внешний URL: превью или готовое вложение
OpenPipeline/pipeline proof --issue 42 --base origin/main --shot after=https://github.com/.../image.png

# Общий пруф с логом Verify и diff
OpenPipeline/pipeline proof --issue 42 --base origin/main --verify "${TMPDIR:-/tmp}/{{TEMP_SLUG}}/verify.txt"

# Только при первой публикации
gh pr comment <PR> --body-file "${TMPDIR:-/tmp}/{{TEMP_SLUG}}/proof/<N>.md"
```

При повторной проверке найди свой комментарий с пруфом в этом PR. Если содержимое изменилось, обнови его через `gh api -X PATCH repos/{owner}/{repo}/issues/comments/<id> -F body=@<файл>`. Если совпадает, пропусти публикацию.

## Для ролей

- Автор собирает и публикует пруф; `fixer` пересобирает его под новый diff; `finalizer` собирает пруф эпика.
- `reviewer` проверяет раздел «Доказательство» по типу задачи. Для старого поля `Visual proof` режим `none` на защищённых путях проверяет PR guard.
- Человек принимает финальный PR эпика и старые задачи, где контракт `Visual proof` требует ручной приёмки.

## Когда не использовать

- Показать нечего и `none` законен — поставь `none — причина`, не собирай пруф.
- Нужно проверить вкус, композицию или бренд — это человек, не агент.
- Нужна приёмка PR ревьюером — `review`.