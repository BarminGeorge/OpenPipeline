#!/usr/bin/env bash
# OpenPipeline test suite.  No bats, no Python: plain bash assertions.

set -o pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1
# shellcheck source=../agents/lib.sh
source agents/lib.sh

PASS=0
FAIL=0

ok() { PASS=$((PASS + 1)); }
bad() { FAIL=$((FAIL + 1)); printf 'FAIL: %s\n' "$*" >&2; }

assert_eq() {
  local expected="$1" actual="$2" label="$3"
  if [[ "$expected" == "$actual" ]]; then ok
  else bad "$label: expected [$expected], got [$actual]"; fi
}

assert_contains() {
  local haystack="$1" needle="$2" label="$3"
  if [[ "$haystack" == *"$needle"* ]]; then ok
  else bad "$label: [$haystack] does not contain [$needle]"; fi
}

assert_true() {
  local label="$1"; shift
  if "$@"; then ok; else bad "$label"; fi
}

assert_false() {
  local label="$1"; shift
  if "$@"; then bad "$label"; else ok; fi
}

BODY='### Goal

На экране видна легенда.

### Context

- src/app/map.py

### Scope

- `src/app/map.py`
- Dockerfile
Не трогать UI
docs/

### Non-goals

Не менять API.

### Acceptance criteria

- [ ] Легенда видна

### Visual proof

python app.py --shot out.png

### Verify

```sh
bash tests/run.sh
```

### Area

ui

### Size

S

### Priority

P1

### Agent notes

<!-- комментарий -->
Проверь легенду.
'

assert_eq "На экране видна легенда." "$(section "$BODY" Goal)" "section goal"
assert_eq "Не менять API." "$(section "$BODY" "Non-goals")" "section non-goals"
assert_eq "ui" "$(section "$BODY" Area)" "section area"
assert_eq "Проверь легенду." "$(section "$BODY" "Agent notes")" "section strips comments"
assert_eq "" "$(section "$BODY" Missing)" "missing section"
assert_eq "bash tests/run.sh" "$(verify_lines "$BODY")" "verify lines"
assert_eq $'src/app/map.py\nDockerfile\ndocs' "$(parse_scope <<<"$(section "$BODY" Scope)")" "parse scope"
assert_eq $'12\n15' "$(parse_depends 'blocked by #12, #15 and #12')" "parse depends"

LABELS=$'state:ready\nclaim:author\npriority:P1\nsize:L\narea:ui'
assert_eq "state:ready" "$(state_of "$LABELS")" "state ready"
assert_eq "state:review" "$(state_of $'state:ready\nstate:review')" "state priority"
assert_eq "state:triage" "$(state_of 'other')" "state default"
assert_eq "author" "$(claim_role "$LABELS")" "claim role"
assert_eq "P1" "$(label_value "$LABELS" priority:)" "label value"
assert_eq "P1" "$(normalize_choice ' p1 ' $'P0\nP1\nP2\nP3' P3)" "normalize choice"
assert_eq "P3" "$(normalize_choice ' nope ' $'P0\nP1\nP2\nP3' P3)" "normalize default"
assert_eq "none" "$(visual_mode 'None — docs')" "visual none"
assert_eq "covered" "$(visual_mode 'Covered by epic #4')" "visual covered"
assert_eq "visual" "$(visual_mode 'python app.py')" "visual default"
assert_eq "7/ui" "$(suggest_branch 7 'ui: легенда слоёв')" "suggest branch"
assert_eq "7" "$(suggest_branch 7 '!!!')" "suggest branch fallback"

assert_eq "12" "$(branch_issue '12/metrics')" "branch issue"
assert_eq "12" "$(branch_issue 'agent/12-old-name')" "branch issue agent"
assert_eq "" "$(branch_issue '12')" "branch issue needs slug"
assert_true "epic branch" is_epic_branch 72 epic/72-ui
assert_false "epic branch wrong" is_epic_branch 72 72/ui
assert_false "epic branch prefix" is_epic_branch 72 epic/720-ui
assert_eq "12" "$(linked_issue 'Closes #12')" "linked closes"
assert_eq "7" "$(linked_issue 'fixes #7 and closes #8')" "linked first"
assert_eq "" "$(linked_issue 'no link')" "linked missing"

assert_true "allowed exact" allowed src/app/map.py src/app/map.py
assert_true "allowed prefix" allowed src/app/map.py src/app
assert_true "allowed glob" allowed docs/x.md 'docs/**'
assert_true "allowed star" allowed docs/x.md 'docs/*.md'
assert_false "allowed outside" allowed README.md src/app
assert_true "overlap" paths_overlap src/a src/a/map.py
assert_false "no overlap" paths_overlap src/a src/b

assert_eq "нужен общий код" "$(deviation_reason $'## Изменения Scope\n\nнужен общий код')" "deviation ru"
assert_eq "reason" "$(deviation_reason $'### Scope changes\n\nreason')" "deviation en"
assert_eq "" "$(deviation_reason $'## Изменения Scope\n\n— нет —')" "deviation placeholder"
assert_eq "" "$(deviation_reason $'## Изменения Scope\n\n<!-- нет -->')" "deviation comment"
assert_eq "причина" "$(deviation_reason $'## Изменения Scope\n\nпричина\n\n## Чеклист')" "deviation stops"

assert_true "protected pipeline" is_protected agents/pipeline
assert_true "protected workflow" is_protected .github/workflows/ci.yml
assert_false "protected src" is_protected src/app/map.py
assert_true "build artifact" is_build_artifact target/debug/app
assert_true "build artifact nested" is_build_artifact node_modules/x/y.js

SECRET_ADD="+token = 'ghp_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'"
SECRET_DEL="-token = 'ghp_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'"
secret_out=$(scan_secrets "$SECRET_ADD")
assert_contains "$secret_out" "GitHub token" "secret detected"
if [[ "$secret_out" == *aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa* ]]; then
  bad "secret value leaked"
else ok; fi
assert_eq "" "$(scan_secrets "$SECRET_DEL")" "secret removed line"
assert_contains "$(scan_secrets "+key = 'AKIAAAAAAAAAAAAAAAAA'")" "AWS" "aws key"

assert_true "none blocks code" none_violations "none — docs" $'M\tsrc/app/map.py' >/dev/null
assert_eq "" "$(none_violations 'none — deps' $'M\trequirements.lock')" "none allows lock"
assert_eq "" "$(none_violations 'visual' $'M\tsrc/app/map.py')" "visual allows code"

assert_eq "pending" "$(checks_state '{"statusCheckRollup":[{"status":"IN_PROGRESS"}]}')" "checks pending"
assert_eq "failed" "$(checks_state '{"statusCheckRollup":[{"conclusion":"FAILURE"}]}')" "checks failed"
assert_eq "ok" "$(checks_state '{"statusCheckRollup":[{"conclusion":"SUCCESS"}]}')" "checks ok"

assert_eq $'merge\tapproved, mergeable and green' "$(merge_decision state:approved 0 none 0 MERGEABLE ok 0)" "merge ok"
assert_eq $'human\tvisual proof is reviewed by a human' "$(merge_decision state:approved 0 visual 0 MERGEABLE ok 0)" "merge visual"
assert_eq $'skip\tPR is a draft' "$(merge_decision state:approved 0 none 0 MERGEABLE ok 1)" "merge draft"
assert_eq $'skip\tchecks are pending' "$(merge_decision state:approved 0 none 0 MERGEABLE pending 0)" "merge pending"
assert_eq $'human\tchecks are red' "$(merge_decision state:approved 0 none 0 MERGEABLE failed 0)" "merge failed"
assert_eq $'skip\tnot approved: state:review' "$(merge_decision state:review 0 none 0 MERGEABLE ok 0)" "merge not approved"

TABLE=$'| # | Этап | PR | Заметка |\n|---|---|----|---------|\n| #12 | queued | — | a \\| b |'
assert_eq $'12\ta | b' "$(parse_table_notes "$TABLE")" "table notes"
UPDATED_FILE=$(mktemp)
if update_table_note "$TABLE" 12 "ready now" >"$UPDATED_FILE"; then ok; else bad "table update found"; fi
UPDATED=$(cat "$UPDATED_FILE")
rm -f "$UPDATED_FILE"
assert_contains "$UPDATED" "ready now" "table update text"
if update_table_note "$TABLE" 99 "x" >/dev/null; then bad "table update missing"; else ok; fi

assert_eq '["a","b"]' "$(json_lines_array $'a\nb' | jq -c .)" "json lines array"

TASK_JSON=$(jq -n --arg body "$BODY" '{
  number: 12, title: "ui: легенда", body: $body, url: "https://example/12",
  state: "OPEN", updatedAt: "2026-01-01T00:00:00Z",
  issueType: {name:"Visual"},
  labels: [{name:"state:ready"},{name:"claim:author"},{name:"size:L"},{name:"area:ui"}],
  assignees: [{login:"agent"}],
  blockedBy: {nodes:[{number:7,state:"OPEN"},{number:6,state:"CLOSED"}]},
  parent: {number:10},
  comments: [
    {body:"review: changes — fix"},
    {body:"fix: accepted"},
    {body:"review: approve"},
    {body:"direction: draft — вариант A"},
    {body:"Поправь отступы.\ndirection: changes — поправь"},
    {body:"Принято.\ndirection: ok — го"}
  ]
}')
load_task "$TASK_JSON"
assert_eq "12" "$T_NUMBER" "task number"
assert_eq "state:ready" "$T_STATE" "task state"
assert_eq "author" "$T_CLAIM" "task claim"
assert_eq "" "$T_SIZE" "task has no size"
assert_eq "null" "$(task_json | jq -r '.size')" "task size json null"
assert_eq "ui" "$T_AREA" "task area label wins"
assert_eq "" "$T_PRIORITY" "task has no priority"
assert_eq "10" "$T_EPIC" "task parent"
assert_eq "7" "$T_BLOCKED_BY" "task open blockers"
assert_eq $'6\n7' "$T_DEPENDS" "task all blockers"
assert_eq "approve" "$T_VERDICT_REVIEW" "task verdict"
assert_eq "1" "$T_VERDICT_ROUNDS" "task rounds"
assert_eq "1" "$T_VERDICT_FIXES" "task fixes"
assert_eq "Visual" "$T_ISSUE_TYPE" "task type"
assert_eq "ok" "$T_DIRECTION" "task direction"
assert_eq "1" "$T_DIRECTION_ROUNDS" "direction rounds"
assert_eq "ok" "$(task_json | jq -r '.direction')" "task direction json"
assert_eq "Проверь легенду." "$T_NOTES" "task notes"

EPIC_JSON=$(jq -n --arg body "$BODY" '{
  number: 20, title: "[EPIC] Карта", body: $body, url: "", state: "OPEN",
  labels: [{name:"kind:epic"}], assignees: [], blockedBy: {nodes:[]}, parent: null, comments: []
}')
load_task "$EPIC_JSON"
assert_eq "P1" "$T_PRIORITY" "epic priority from body"
assert_eq "S" "$T_SIZE" "epic size from body"
assert_eq "S" "$(task_json | jq -r '.size')" "epic size json"
assert_eq "1" "$T_IS_EPIC" "epic flag"

assert_eq "your-github-login" "$(agents/pipeline config human)" "config human"
assert_eq "main" "$(agents/pipeline config default_branch)" "config branch"
assert_true "config json" jq -e '.protected_paths | index("agents/pipeline")' <<<"$(agents/pipeline config json)" >/dev/null

for f in agents/lib.sh agents/pipeline install.sh tests/run.sh tests/fake-gh; do
  if bash -n "$f"; then ok; else bad "syntax: $f"; fi
done

# ---------------------------------------------------------------------------
# offline CLI smoke tests with a stub gh
# ---------------------------------------------------------------------------

SMOKE=$(mktemp -d)
mkdir -p "$SMOKE/bin" "$SMOKE/fixtures"
cp tests/fake-gh "$SMOKE/bin/gh"
chmod +x "$SMOKE/bin/gh"
FIX="$SMOKE/fixtures"
export FAKE_GH_DIR="$FIX"

jq -n --arg body "$BODY" '{
  number: 12, title: "ui: легенда",
  body: ($body | sub("python app.py --shot out.png"; "none — backend")),
  url: "https://x/12",
  state: "OPEN", updatedAt: "2026-01-01T00:00:00Z",
  labels: [{name:"state:approved"},{name:"claim:author"},{name:"size:L"},{name:"area:ui"}],
  assignees: [{login:"agent"}], blockedBy: {nodes:[]}, parent: {number:10},
  comments: [{body:"review: approve"}]
}' >"$FIX/issue-12.json"
jq -n --arg body "$BODY" '{
  number: 13, title: "ready task", body: $body, url: "https://x/13",
  state: "OPEN", updatedAt: "2026-01-01T00:00:00Z",
  labels: [{name:"state:ready"},{name:"size:S"},{name:"area:ui"}],
  assignees: [], blockedBy: {nodes:[]}, parent: {number:10}, comments: []
}' >"$FIX/issue-13.json"
jq -n --arg body "$BODY" '{
  number: 14, title: "visual no direction", body: $body, url: "https://x/14",
  state: "OPEN", updatedAt: "2026-01-01T00:00:00Z",
  issueType: {name:"Visual"},
  labels: [{name:"state:fix"},{name:"area:ui"}],
  assignees: [], blockedBy: {nodes:[]}, parent: null, comments: []
}' >"$FIX/issue-14.json"
jq -n --arg body "$BODY" '{
  number: 15, title: "visual ok", body: $body, url: "https://x/15",
  state: "OPEN", updatedAt: "2026-01-01T00:00:00Z",
  issueType: {name:"Visual"},
  labels: [{name:"state:fix"},{name:"area:ui"}],
  assignees: [], blockedBy: {nodes:[]}, parent: null,
  comments: [{body:"direction: draft — A"},{body:"direction: ok — го"}]
}' >"$FIX/issue-15.json"
jq -n --arg body "$BODY" '{
  number: 20, title: "[EPIC] Карта", body: $body, url: "https://x/20",
  state: "OPEN", updatedAt: "2026-01-01T00:00:00Z",
  labels: [{name:"kind:epic"},{name:"state:triage"},{name:"priority:P1"},{name:"size:M"},{name:"area:docs"}],
  assignees: [], blockedBy: {nodes:[]}, parent: null, comments: [], milestone: {title:"MVP"}
}' >"$FIX/issue-20.json"
jq -s '.' "$FIX/issue-12.json" "$FIX/issue-13.json" "$FIX/issue-20.json" >"$FIX/issues-open.json"
cp "$FIX/issues-open.json" "$FIX/issues-all.json"
printf '[]\n' >"$FIX/issues-closed.json"
jq -n '{
  number: 34, body: "Closes #12", headRefName: "12/ui", baseRefName: "main",
  mergeable: "MERGEABLE", isDraft: false, labels: [],
  statusCheckRollup: [{status:"COMPLETED", conclusion:"SUCCESS"}]
}' >"$FIX/pr-34.json"
printf '[{"number":34,"body":"Closes #12","headRefName":"12/ui"}]\n' >"$FIX/prs.json"
printf '[]\n' >"$FIX/labels-remote.json"
printf '{"nameWithOwner":"o/r"}\n' >"$FIX/repo.json"
printf '{"html_url":"https://x/comment"}\n' >"$FIX/api.json"
: >"$FIX/actions"

run_pipeline() { PATH="$SMOKE/bin:$PATH" agents/pipeline "$@"; }

out=$(run_pipeline ready)
assert_contains "$out" "#13" "smoke ready"

out=$(run_pipeline show 12 --json)
assert_eq "12" "$(jq -r '.number' <<<"$out")" "smoke show number"
assert_eq "author" "$(jq -r '.claim' <<<"$out")" "smoke show claim"
assert_eq "10" "$(jq -r '.epic' <<<"$out")" "smoke show epic"

out=$(run_pipeline status --json)
assert_eq "1" "$(jq -r '.active' <<<"$out")" "smoke status active"
assert_eq "1" "$(jq -r '.counts["state:approved"]' <<<"$out")" "smoke status counts"

out=$(run_pipeline children 10 --json)
assert_eq "2" "$(jq -r 'length' <<<"$out")" "smoke children count"

out=$(run_pipeline roadmap)
assert_contains "$out" "### Эпики" "smoke roadmap"
assert_contains "$out" "#20" "smoke roadmap epic"

out=$(run_pipeline proof --issue 12 --out "$SMOKE/proof.md")
assert_eq "$SMOKE/proof.md" "$out" "smoke proof path"
assert_contains "$(cat "$SMOKE/proof.md")" "Visual proof #12" "smoke proof content"

out=$(run_pipeline proof --issue 12 --out "$SMOKE/proof-video.md" --video after=https://example.com/demo.mp4)
assert_contains "$(cat "$SMOKE/proof-video.md")" "## Видео" "smoke proof video section"
assert_contains "$(cat "$SMOKE/proof-video.md")" "https://example.com/demo.mp4" "smoke proof video url"

out=$(run_pipeline proof --issue 12 --out "$SMOKE/proof-local.md" --shot after=after.png 2>/dev/null)
assert_contains "$(cat "$SMOKE/proof-local.md")" "![after](after.png)" "smoke proof local shot"

out=$(run_pipeline merge --pr 34)
assert_contains "$out" "merge — approved" "smoke merge decision"
assert_contains "$(cat "$FIX/actions")" "pr merge 34" "smoke merge action"
assert_contains "$(cat "$FIX/actions")" "done:" "smoke merge done"

if run_pipeline stage 14 review >"$SMOKE/stage14.out" 2>&1; then
  bad "visual gate should fail without direction"
else ok; fi
assert_contains "$(cat "$SMOKE/stage14.out")" "направление" "visual gate message"

out=$(run_pipeline stage 15 review 2>&1)
assert_contains "$out" "state:review" "visual gate passes"

out=$(run_pipeline show 15 --json)
assert_eq "ok" "$(jq -r '.direction' <<<"$out")" "smoke show direction"

if run_pipeline labels --check >"$SMOKE/labels.out" 2>&1; then
  bad "smoke labels check should fail on empty remote"
else ok; fi
assert_contains "$(cat "$SMOKE/labels.out")" "создать" "smoke labels diff"

rm -rf "$SMOKE"

printf '\n%d passed, %d failed\n' "$PASS" "$FAIL"
((FAIL == 0))
