# GitHub Actions

Actions можно использовать как триггер, если не нужны Orca Bots. Схема: метка запускает job, job вызывает harness.

```yaml
name: pipeline
on:
  issues:
    types: [labeled]
  pull_request:
    types: [labeled]

concurrency:
  group: pipeline-${{ github.event.issue.number || github.event.pull_request.number }}
  cancel-in-progress: false

jobs:
  author:
    if: github.event.label.name == 'state:ready'
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: |
          <harness> "Ты author в OpenPipeline. issue: #${{ github.event.issue.number }}.
          Прочитай agents/author/role.md и agents/rules/events.md. Сделай переход."
        env:
          GH_TOKEN: ${{ secrets.PIPELINE_TOKEN }}

  reviewer:
    if: github.event.label.name == 'state:review'
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: |
          <harness> "Ты reviewer в OpenPipeline. PR: #${{ github.event.pull_request.number }}.
          Прочитай agents/reviewer/role.md. Сделай ревью и поставь stage."
        env:
          GH_TOKEN: ${{ secrets.PIPELINE_TOKEN }}

  merge:
    if: github.event.label.name == 'state:approved'
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: python agents/merge.py --issue ${{ github.event.issue.number }}
        env:
          GH_TOKEN: ${{ secrets.PIPELINE_TOKEN }}
```

Важно:

- `secrets.PIPELINE_TOKEN` — PAT/GitHub App, а не `GITHUB_TOKEN`: метки, поставленные через `GITHUB_TOKEN`, не запускают новые workflow.
- `concurrency` по номеру issue/PR не даёт двум job работать над одной задачей.
- Глобальные лимиты — отдельная `concurrency`-группа на writers/reviewers или слот-метки.
- `epic_watch` и `merge` лучше запускать скриптами, а не LLM-сессией.
