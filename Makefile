ifeq ($(OS),Windows_NT)
PYTHON ?= python
else
PYTHON ?= python3
endif

HUMAN ?= $(shell $(PYTHON) agents/config.py human)
DEFAULT_BRANCH ?= $(shell $(PYTHON) agents/config.py default_branch)
BASE ?= origin/$(DEFAULT_BRANCH)
N ?=
ISSUE ?=
AGENT ?= agent
ROLE ?= author
NOTE ?=
BY ?=
BODY ?=
JSON ?=
FORCE ?=
APPLY ?=
OUT ?=

.DEFAULT_GOAL := help

.PHONY: help setup task-ready task-show task-promote task-claim task-block task-release task-review task-human task-resume task-done task-status task-children task-table task-note proof roadmap roadmap-check project-sync claims labels-check labels-sync pr-guard pr-human conductor conductor-once conductor-dry docs-check python-check python-test check

help:
	@echo Задачи:
	@echo   make task-ready
	@echo   make task-show N=12
	@echo   make task-promote N=12
	@echo   make task-claim N=12 AGENT=codex [ROLE=author^|fixer^|reviewer]
	@echo   make task-block N=12 BY=7
	@echo   make task-release N=12
	@echo   make task-review N=12
	@echo   make task-human N=12 NOTE="нужно решение"
	@echo   make task-resume N=12
	@echo   make task-done N=12
	@echo   make task-status
	@echo   make task-children N=10
	@echo   make task-table N=10            - таблица эпика по детям
	@echo   make task-table N=10 BODY=path - таблица эпика вручную
	@echo   make task-note N=10 ISSUE=12 NOTE="..." - заметка в таблице эпика
	@echo   make proof N=12 [BASE=origin/$(DEFAULT_BRANCH)] [OUT=path]
	@echo   make roadmap          - пересобрать карту в agents/roadmap.md
	@echo   make conductor        - запустить кондуктор (loop)
	@echo   make conductor-once   - один тик кондуктора
	@echo   make conductor-dry    - план кондуктора без действий
	@echo   make project-sync     - догнать Project под issues
	@echo   make claims           - dry-run: снять протухшие claim:* [APPLY=1]
	@echo Проверки:
	@echo   make python-check / python-test / docs-check / roadmap-check / labels-check / check
	@echo   Добавь свои fmt/lint/test перед python-check в цель check.
	@echo Служебное:
	@echo   make setup            - включить git-хук (core.hooksPath=.githooks)
	@echo   make pr-guard         - запустить PR guard (нужны PR_BODY/PR_BRANCH/BASE/PR_NUMBER)
	@echo   make pr-human N=12 NOTE="..." - передать PR человеку (assignee + needs-human)

setup:
	git config core.hooksPath .githooks
	@echo "hook: core.hooksPath=.githooks"

task-ready:
	$(PYTHON) agents/task.py ready $(if $(JSON),--json)

task-show:
	$(PYTHON) agents/task.py show $(N) $(if $(JSON),--json)

task-promote:
	$(PYTHON) agents/task.py promote $(N)

task-claim:
	$(PYTHON) agents/task.py claim $(N) --agent $(AGENT) --role $(ROLE) $(if $(FORCE),--force) $(if $(JSON),--json)

task-block:
	$(PYTHON) agents/task.py block $(N) --by $(BY) $(if $(NOTE),--note "$(NOTE)")

task-release:
	$(PYTHON) agents/task.py release $(N) $(if $(NOTE),--note "$(NOTE)")

task-review:
	$(PYTHON) agents/task.py review $(N)

task-human:
	$(PYTHON) agents/task.py human $(N) $(if $(NOTE),--note "$(NOTE)")

task-resume:
	$(PYTHON) agents/task.py resume $(N) $(if $(NOTE),--note "$(NOTE)")

task-done:
	$(PYTHON) agents/task.py done $(N)

task-status:
	$(PYTHON) agents/task.py status $(if $(JSON),--json)

task-children:
	$(PYTHON) agents/task.py children $(N) $(if $(JSON),--json)

task-table:
	$(PYTHON) agents/task.py table $(N) $(if $(BODY),--body-file "$(BODY)",--auto) $(if $(JSON),--json)

task-note:
	$(PYTHON) agents/task.py note $(N) --issue $(ISSUE) --note "$(NOTE)" $(if $(JSON),--json)

proof:
	$(PYTHON) agents/proof.py --issue $(N) --base $(BASE) $(if $(OUT),--out "$(OUT)")

roadmap:
	$(PYTHON) agents/roadmap.py --update

roadmap-check:
	$(PYTHON) agents/roadmap.py --check

project-sync:
	$(PYTHON) agents/task.py project-sync $(if $(APPLY),--apply)

claims:
	$(PYTHON) agents/task.py stale $(if $(APPLY),--apply)

labels-check:
	$(PYTHON) agents/labels.py --check

labels-sync:
	$(PYTHON) agents/labels.py --apply

pr-guard:
	$(PYTHON) agents/pr_guard.py

pr-human:
	$(PYTHON) agents/task.py pr-human $(N) $(if $(NOTE),--note "$(NOTE)")

conductor:
	$(PYTHON) agents/conductor.py $(if $(REPO),--repo $(REPO))

conductor-once:
	$(PYTHON) agents/conductor.py --once $(if $(REPO),--repo $(REPO))

conductor-dry:
	$(PYTHON) agents/conductor.py --once --dry-run $(if $(REPO),--repo $(REPO))

docs-check:
	$(PYTHON) agents/check_docs.py

PYTHON_DIRS := agents $(if $(wildcard tests),tests)
CHECK_DEPS := python-check docs-check $(if $(wildcard tests),python-test)

python-check:
	$(PYTHON) -m compileall -q $(PYTHON_DIRS)

python-test:
	$(PYTHON) -m unittest discover -s tests

check: $(CHECK_DEPS)
