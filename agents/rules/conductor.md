# Кондуктор

`agents/conductor.py` — единственный компонент, который двигает работу между ролями. Это не LLM-сессия: обычный Python-процесс читает состояние GitHub через `gh`, принимает решения, ставит claim, запускает воркера harness и записывает результат. Роли (`planner`, `author`, `reviewer`, `fixer`) — stateless-исполнители одного перехода.

Кондуктор нужен потому, что pull-модель без единого процесса даёт гонки за claim, глобальный WIP не собирается из stateless workflow, а несколько эпиков требуют общей очереди и приоритета. GitHub Actions для этого не обязательны: кондуктор работает на том же сервере, что и harness, и не тратит минуты Actions.

## Что нужно

- Python 3.10+ и `gh`, авторизованный под владельцем репозитория.
- Клон репозитория на сервере: кондуктору нужен `git` для финального пруфа эпика.
- Harness на этом же сервере (или доступный по webhook). Сервер должен быть включён: без машины очередь стоит.
- `git fetch origin` доступен; основная ветка — `main`.

## Запуск

```powershell
make conductor-dry     # один тик, только план: ничего не меняет
make conductor-once    # один тик, выполняет действия
make conductor         # цикл, интервал из PIPELINE_CONDUCTOR_INTERVAL
```

Служба на Windows — Task Scheduler («При запуске», `pythonw.exe agents/conductor.py`) или NSSM. Рабочий каталог — корень репозитория, stderr — в лог-файл.

Проверка перед первым запуском:

1. `make labels-sync` — метки соответствуют `.github/labels.json`.
2. `make conductor-dry` — план не пустой и не содержит неожиданных merge.
3. Запустить один реальный эпик с `PIPELINE_LAUNCH_MODE=dry`: план появится в логе, GitHub не изменится.
4. Подключить `command` или `webhook` и повторить.

## Настройка

Переменные окружения (значения по умолчанию — в `agents/conductor.py`):

| переменная | смысл |
|---|---|
| `PIPELINE_CONDUCTOR_REPO` | `OWNER/REPO`, если запуск вне клона |
| `PIPELINE_CONDUCTOR_INTERVAL` | секунд между тиками, по умолчанию 60 |
| `PIPELINE_CONDUCTOR_MAX_EPICS` | сколько эпиков вести одновременно, по умолчанию 2 |
| `PIPELINE_CONDUCTOR_MAX_WRITERS` | одновременно `author` + `fixer`, по умолчанию 2 |
| `PIPELINE_CONDUCTOR_MAX_REVIEWERS` | одновременно `reviewer`, по умолчанию 1 |
| `PIPELINE_CONDUCTOR_MAX_ROUNDS` | раундов `review: changes` до человека, по умолчанию 3 |
| `PIPELINE_CONDUCTOR_STATE` | путь к SQLite, по умолчанию `agents/.conductor/state.sqlite` |
| `PIPELINE_CONDUCTOR_JOBS` | каталог job-файлов, по умолчанию `agents/.conductor/jobs` |
| `PIPELINE_LAUNCH_MODE` | `dry`, `command` или `webhook` |
| `PIPELINE_LAUNCH_COMMAND` | команда для `command`-режима |
| `PIPELINE_LAUNCH_WEBHOOK` | URL webhook harness |
| `PIPELINE_LAUNCH_TOKEN` | bearer для webhook, если нужен |
| `PIPELINE_NOTIFIER_TOKEN` | PAT machine user / GitHub App для `@`-упоминаний |
| `PIPELINE_HUMAN` | GitHub-логин человека, по умолчанию из `pipeline.config.json` |

`agents/.conductor/` в `.gitignore`: SQLite и job-файлы не коммитятся.

## harness-адаптер

Job-файл пишется всегда, до пробуждения воркера:

```json
{
  "role": "reviewer",
  "issue": 12,
  "pr": 34,
  "base": "epic/10-map",
  "branch": "12/user-avatar",
  "repo": "OWNER/REPO",
  "mode": "work",
  "note": "",
  "prompt": "Ты reviewer в OpenPipeline...",
  "job_path": "agents/.conductor/jobs/reviewer-12-34-20261209T120000Z.json"
}
```

Режимы:

- `dry` — только план в логе, без claim, merge и записи в GitHub. Это безопасный режим по умолчанию.
- `command` — кондуктор выполняет `PIPELINE_LAUNCH_COMMAND`, подставляя `{job}`, `{role}`, `{issue}`, `{pr}`, `{base}`, `{repo}`. Например:
  ```powershell
  $env:PIPELINE_LAUNCH_COMMAND = 'orca run --bot {role} --prompt "job: {job}"'
  ```
  Команда считается доверенной локальной настройкой; она выполняется через shell. Примеры для разных harness — `agents/harness/`.
- `webhook` — POST JSON job-файла на `PIPELINE_LAUNCH_WEBHOOK` с `Authorization: Bearer`, если задан `PIPELINE_LAUNCH_TOKEN`. webhook harness должен разбудить бота с промптом из `prompt`.

Воркер должен уметь одно: прочитать job-файл, загрузить `agents/<role>/role.md`, `agents/rules/agent-pipeline.md` и скиллы роли, сделать переход и завершиться. Он не ищет работу сам и не запускает другие роли.

Если harness не запускает воркера три раза подряд, кондуктор снимает claim и зовёт человека. Ошибка запуска не «залипает»: следующий тик повторит попытку.

## Что делает тик

1. Читает открытые и закрытые issues, открытые PR, комментарии/ревью и ветки `epic/*`.
2. Снимает протухшие claim (TTL 12 ч по активности issue/PR).
3. Находит отзыв человека в финальном PR эпика после последнего `human:` и запускает `planner` в rework.
4. Создаёт ветку эпика при первом готовом ребёнке.
5. Ревью/merge: `review: approve` + `MERGEABLE` + нет красных проверок → squash-merge, `task-done`, явное закрытие ребёнка; `review: changes` → `fixer`; нет вердикта → `reviewer`; три раунда → человек.
6. Авторы: `state:ready`, без claim, без `needs-human`/blocked-by, в пределах `MAX_WRITERS` и `MAX_EPICS`, без пересечения `Scope`.
7. Все дети закрыты — собирает финальный PR эпика: `proof.py` на временном worktree, `Closes #<эпик>`, `pr-human`.
8. Watchdog: `state:review` без PR, approve без merge, эпик без финальной ветки — либо исправляет, либо зовёт человека.

`rework` не пересоздаёт PR: `planner` работает в той же ветке и в том же PR. Если нужны правки в существующем diff, он заводит ребёнка с `Scope` по путям из PR; кондуктор запускает на нём `author`, PR ребёнка вливается в ветку эпика.

## Merge-гейт

Кондуктор мержит только:

- подзадачу эпика — в ветку эпика;
- прямую задачу с `Visual proof: none` — в `main`.

Не мержит `visual`-задачи, финальный PR эпика, PR с `needs-human`, конфликтом, красными проверками или без `review: approve`.

«Зелёные проверки» — это `make check` и CI проекта, если он включён. `statusCheckRollup` может быть пустым, и это нормально. Если проверки pending — кондуктор ждёт, а не зовёт человека.

## Уведомления

Воркеры и `gh` ходят под владельцем, поэтому self-mention не уведомляет. Варианты:

1. **Machine user / GitHub App (рекомендуется).** Отдельный аккаунт с write-доступом, PAT в `PIPELINE_NOTIFIER_TOKEN`. Кондуктор комментирует `@<человек>` от него. Для branch protection этот аккаунт может давать настоящий `APPROVE`, но владелец-админ всё равно может обойти защиту — это процессный гейт.
2. **Workflow `notify-human.yml`** — запасной вариант, пока Actions доступны. Кондуктор ставит `needs-human` через `make pr-human`/`make task-human`, workflow цитирует причину от `github-actions[bot]`.

Если задан `PIPELINE_NOTIFIER_TOKEN`, уведомление уйдёт от machine user, даже когда Actions лежат.

## Ограничения

- Один кондуктор на репозиторий. Два процесса дадут дубли claim и merge.
- Кондуктор не пишет код и не ревьюит. Все решения о содержании — у ролей.
- Кондуктор не закрывает эпик: это делает человек merge финального PR.
- Claim в GitHub не атомарный, но кондуктор — один процесс, поэтому гонки нет. Если воркер запущен вручную, он ставит claim сам, а кондуктор видит его и не дублирует.
- Если сервер спит, очередь стоит. Для 24/7 нужен сервер, который не засыпает.
