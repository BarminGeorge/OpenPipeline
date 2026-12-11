---
name: visual-proof
description: Собирает визуальную приёмку как GitHub-rendered markdown: скриншоты before/after, видео, trace, mermaid, diff и лог `Verify`. Используй, когда автору или finalizer нужно доказать видимое изменение. Не используй, когда показать нечего: поставь `none` с причиной; для проверки вкуса и направления.
---

# Visual proof

Пруф — markdown, по которому человек на GitHub за секунды понимает, что изменилось. GitHub рендерит текст, `mermaid` и fenced `diff`; пруф живёт комментарием к PR или issue. Каноническое определение — здесь, остальные документы ссылаются на него.

## Что считается пруфом

| Тип изменения | Что в пруфе |
|---------------|-------------|
| UI, статичное состояние | Скриншот реального изменения; URL в пруфе. Если «до» нет — один скриншот. |
| UI, движение или сценарий | Видео или GIF: анимация, переход, drag, несколько шагов, тайминг. Прикрепи к PR и дай URL. |
| CLI, API, логика | Таблица «вход → ожидаемо/фактически» и лог `Verify`. |
| Данные и ассеты | Ссылка на артефакт в репозитории и метаданные. |
| Архитектура/рефактор | Mermaid-схема и delta изменённых путей; не скриншот. |
| Документация | Отрендеренный markdown или diff. |
| Нет видимого изменения | `none — <причина>`, только если показать нечего. |

Пруф готов, если человек отвечает «да/нет» на каждый пункт `Acceptance criteria`.

## Кто проверяет

Агент проверяет механику: состав, состояния (hover, focus, disabled, empty, error, loading), ширины, обрезку, токены, reduced-motion. Человек проверяет направление и вкус: «так/не так», композицию, бренд. «Красиво» агент не подтверждает: у `Visual`-задачи направление утверждается заранее протоколом `direction:`.

## Правила

- Goal и Acceptance criteria — отрендеренным текстом, не raw.
- Diff — fenced ```` ```diff ```` с подсветкой GitHub.
- Ссылки на файлы — кликабельные, абсолютный blob URL на commit sha.
- Пустых секций нет.
- «Как проверить» вместо «Пересборки»: команды `Verify` только если diff меняет код или ассеты. Для docs-only секции нет.
- Текст — по `agents/rules/writing.md`.

## Когда `none`

`Visual proof: none — <причина>` допустим, если показать реально нечего:

- bump зависимости без изменения поведения;
- комментарий, опечатка, переименование без эффекта;
- CI/конфиг, который не меняет вывод;
- тест на уже покрытое поведение.

`none` **запрещён**, если diff трогает `src/**` или `assets/`, или в `Acceptance` есть наблюдаемое поведение. `PR guard` блокирует `none` на этих путях. Подзадача эпика вместо своего пруфа пишет `covered by epic #N`.

## Артефакт

Путь — `${TMPDIR:-/tmp}/{{TEMP_SLUG}}/proof/<N>.md`; в репозиторий не коммитится, в PR или issue — markdown-комментарий. Одинаковые issue, diff и входные файлы дают одинаковый пруф.

## Сборка

`gh` с `--attach` загружает локальный файл в комментарий и переписывает ссылку в теле на URL. Локальный путь в теле — относительно файла пруфа.

```bash
# Архитектура: mermaid-схема
agents/pipeline proof --issue 10 --base origin/main --mermaid arch=docs/architecture.mmd

# UI: скриншот рядом с пруфом; gh загрузит его в комментарий
mkdir -p "${TMPDIR:-/tmp}/{{TEMP_SLUG}}/proof"
cp after.png "${TMPDIR:-/tmp}/{{TEMP_SLUG}}/proof/"
agents/pipeline proof --issue 42 --base origin/main --shot after=after.png \
  --out "${TMPDIR:-/tmp}/{{TEMP_SLUG}}/proof/42.md"
gh pr comment <PR> --body-file "${TMPDIR:-/tmp}/{{TEMP_SLUG}}/proof/42.md" \
  --attach "${TMPDIR:-/tmp}/{{TEMP_SLUG}}/proof/after.png"

# UI с движением: видео или GIF вместо набора скриншотов
mkdir -p "${TMPDIR:-/tmp}/{{TEMP_SLUG}}/proof"
cp demo.mp4 "${TMPDIR:-/tmp}/{{TEMP_SLUG}}/proof/"
agents/pipeline proof --issue 42 --base origin/main --video after=demo.mp4 \
  --out "${TMPDIR:-/tmp}/{{TEMP_SLUG}}/proof/42.md"
gh pr comment <PR> --body-file "${TMPDIR:-/tmp}/{{TEMP_SLUG}}/proof/42.md" \
  --attach "${TMPDIR:-/tmp}/{{TEMP_SLUG}}/proof/demo.mp4"

# Внешний URL: превью или готовое вложение
agents/pipeline proof --issue 42 --base origin/main --shot after=https://github.com/.../image.png

# Общий пруф с логом Verify и diff
agents/pipeline proof --issue 42 --base origin/main --verify "${TMPDIR:-/tmp}/{{TEMP_SLUG}}/verify.txt"

# Скрипт печатает путь; опубликуй пруф комментарием
gh pr comment <PR> --body-file "${TMPDIR:-/tmp}/{{TEMP_SLUG}}/proof/<N>.md"
```

## Для ролей

- Автор собирает и публикует пруф; `fixer` пересобирает его под новый diff; `finalizer` собирает пруф эпика.
- `reviewer` пруф не проверяет: это доказательство для человека. `none` на запрещённых путях ловит `PR guard`.
- Человек смотрит пруф у `visual`-задач и финального PR эпика; подзадачу мержит merge bot.
- У `Visual`-задачи направление утверждается раньше пруфа: `direction:` в issue, плейбук `visual`.

## Когда не использовать

- Показать нечего и `none` законен — поставь `none — причина`, не собирай пруф.
- Нужно проверить вкус, композицию или бренд — это человек, не агент.
- Нужна приёмка PR ревьюером — `review`.