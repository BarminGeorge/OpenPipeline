# GitHub Actions

Actions можно использовать как триггер, если не нужны Orca Bots. Схема: метка на
issue запускает job, job вызывает harness. Номер PR роль находит сама через
`OpenPipeline/pipeline brief` / `related_prs`.

```yaml
name: pipeline
on:
  issues:
    types: [labeled]

concurrency:
  group: pipeline-${{ github.event.issue.number }}
  cancel-in-progress: false

jobs:
  author:
    if: github.event.label.name == 'state:ready'
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: |
          <harness> --agent author "issue: #${{ github.event.issue.number }}.
          Запусти OpenPipeline/pipeline brief ${{ github.event.issue.number }} --role author
          и сделай один переход."
        env:
          GH_TOKEN: ${{ secrets.PIPELINE_TOKEN }}

  reviewer:
    if: github.event.label.name == 'state:review'
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: |
          <harness> --agent reviewer "issue: #${{ github.event.issue.number }}.
          Запусти OpenPipeline/pipeline brief ${{ github.event.issue.number }} --role reviewer;
          PR найди через related_prs. Сделай ревью и поставь stage."
        env:
          GH_TOKEN: ${{ secrets.PIPELINE_TOKEN }}

  merge:
    if: github.event.label.name == 'state:approved'
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: OpenPipeline/pipeline merge --issue ${{ github.event.issue.number }}
        env:
          GH_TOKEN: ${{ secrets.PIPELINE_TOKEN }}
```

Важно:

- Все события `issues: [labeled]` передают `issue: #${{ github.event.issue.number }}`.
  Для `pull_request: [labeled]` используй `github.event.pull_request.number`;
  не смешивай их в одном job.
- `secrets.PIPELINE_TOKEN` — PAT/GitHub App, а не `GITHUB_TOKEN`: метки,
  поставленные через `GITHUB_TOKEN`, не запускают новые workflow.
- `concurrency` по номеру issue не даёт двум job работать над одной задачей.
- `merge` и `epic-watch` запускай командами, а не LLM-сессией.
- `ci.yml` в шаблоне не требует `install.sh` и `tests/run.sh`: в целевом
  проекте их нет. Полные тесты шаблона — отдельный `template-ci.yml`.
