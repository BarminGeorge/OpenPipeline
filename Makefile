ifeq ($(OS),Windows_NT)
PYTHON ?= python
else
PYTHON ?= python3
endif

HUMAN ?= $(shell $(PYTHON) agents/config.py human)
DEFAULT_BRANCH ?= $(shell $(PYTHON) agents/config.py default_branch)
BASE ?= origin/$(DEFAULT_BRANCH)
N ?=
AGENT ?= agent
NOTE ?=
BY ?=
JSON ?=
FORCE ?=
APPLY ?=
OUT ?=

.DEFAULT_GOAL := help

.PHONY: help setup task-ready task-show task-promote task-claim task-heartbeat task-block task-release task-review task-human task-resume task-done task-deps task-status task-children proof pr-guard pr-human docs-check python-check python-test check

help:
	@echo Задачи:
	@echo   make task-ready
	@echo   make task-show N=12
	@echo   make task-promote N=12
	@echo   make task-claim N=12 AGENT=codex
	@echo   make task-heartbeat N=12 NOTE="tests pass"
	@echo   make task-block N=12 BY=7
	@echo   make task-release N=12
	@echo   make task-review N=12
	@echo   make task-human N=12 NOTE="нужно решение"
	@echo   make task-resume N=12
	@echo   make task-done N=12
	@echo   make task-deps / task-deps APPLY=1
	@echo   make task-status
	@echo   make task-children N=10
	@echo   make proof N=12 [BASE=origin/$(DEFAULT_BRANCH)] [OUT=path]
	@echo Проверки:
	@echo   make python-check / python-test / docs-check / check
	@echo Прочее:
	@echo   make setup            - включить git-хук (core.hooksPath=.githooks)
	@echo   make pr-guard         - локальный PR guard (нужны PR_BODY/PR_BRANCH/BASE/PR_NUMBER)
	@echo   make pr-human N=12   - назначить человека assignee на PR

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
	$(PYTHON) agents/task.py claim $(N) --agent $(AGENT) $(if $(FORCE),--force) $(if $(JSON),--json)

task-heartbeat:
	$(PYTHON) agents/task.py heartbeat $(N) $(if $(NOTE),--note "$(NOTE)")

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

task-deps:
	$(PYTHON) agents/task.py deps $(if $(APPLY),--apply)

task-status:
	$(PYTHON) agents/task.py status $(if $(JSON),--json)

task-children:
	$(PYTHON) agents/task.py children $(N) $(if $(JSON),--json)

proof:
	$(PYTHON) tools/proof.py --issue $(N) --base $(BASE) $(if $(OUT),--out "$(OUT)")

pr-guard:
	$(PYTHON) agents/pr_guard.py

pr-human:
	gh pr edit $(N) --add-assignee $(HUMAN)

docs-check:
	$(PYTHON) agents/check_docs.py

python-check:
	$(PYTHON) -m compileall -q tools agents

python-test:
	$(PYTHON) -m unittest discover -s agents/tests

check: python-check python-test docs-check
