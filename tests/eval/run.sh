#!/usr/bin/env bash
# Deterministic end-to-end eval: an author produces a PR and a reviewer accepts it.
# No network, no model: the role steps are shell commands.  It checks that the
# contract, skills and guard still lead to an accepted PR.
set -o pipefail
export OPENPIPELINE_PUBLISH=false

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
PASS=0
FAIL=0

ok() { PASS=$((PASS + 1)); }
bad() { FAIL=$((FAIL + 1)); printf 'FAIL: %s\n' "$*" >&2; }
assert_contains() {
  local haystack="$1" needle="$2" label="$3"
  if [[ "$haystack" == *"$needle"* ]]; then ok; else bad "$label: [$haystack] does not contain [$needle]"; fi
}

TMP="$ROOT/.tmp-eval.$$"
rm -rf "$TMP"
trap 'rm -rf "$TMP"' EXIT

REPO="$TMP/repo"
ORIGIN="$TMP/origin.git"
BIN="$TMP/bin"
FIX="$TMP/fixtures"
mkdir -p "$REPO" "$BIN" "$FIX"

GIT_BIN=$(command -v git 2>/dev/null || command -v git.exe 2>/dev/null || true)
if [[ -n "$GIT_BIN" && "$GIT_BIN" == *.exe ]]; then
  printf '#!/usr/bin/env bash\nexec "%s" "$@"\n' "$GIT_BIN" >"$BIN/git"
  chmod +x "$BIN/git"
fi

cp -R "$ROOT/OpenPipeline" "$ROOT/.github" "$ROOT/pipeline.config.json" "$REPO/"
cp "$ROOT/tests/fake-gh" "$BIN/gh"
chmod +x "$BIN/gh"
export PATH="$BIN:$PATH"
export FAKE_GH_DIR="$FIX"

cd "$REPO" || exit 1
git init -q -b main
git config user.email eval@example.com
git config user.name eval
git config core.autocrlf false
git add -A
git commit -qm "init"
git init -q --bare ../origin.git
git remote add origin ../origin.git
git push -qu origin main

BODY='### Goal

Появляется страница про eval.

### Context

- docs/eval.md

### Scope

docs/

### Non-goals

Не менять код.

### Acceptance criteria

- [ ] docs/eval.md существует

### Visual proof

none — только документация

### Verify

test -f docs/eval.md
'

issue_json() {
  local number="$1" state="$2" comments="$3"
  jq -n --argjson number "$number" --arg state "$state" --arg body "$BODY" \
    --argjson comments "$comments" '{
      number:$number, title:"docs: eval", body:$body, url:("https://x/" + ($number|tostring)),
      state:"OPEN", updatedAt:"2026-01-01T00:00:00Z",
      labels:[{name:$state}], assignees:[], blockedBy:{nodes:[]}, parent:null,
      comments:$comments}' >"$FIX/issue-$number.json"
}

pr_json() {
  local number="$1" head="$2" body="$3"
  jq -n --argjson number "$number" --arg head "$head" --arg body "$body" \
    '{number:$number, body:$body, headRefName:$head, baseRefName:"main",
      mergeable:"MERGEABLE", isDraft:false, labels:[], statusCheckRollup:[{status:"COMPLETED", conclusion:"SUCCESS"}]}' \
    >"$FIX/pr-$number.json"
  jq -n --argjson number "$number" --arg head "$head" --arg body "$body" \
    '[{number:$number, body:$body, headRefName:$head}]' >"$FIX/prs.json"
}

issue_json 1 state:ready '[]'
pr_json 10 1/eval 'Closes #1'
printf '[]\n' >"$FIX/labels-remote.json"
printf '{"nameWithOwner":"eval/repo"}\n' >"$FIX/repo.json"
printf '{"html_url":"https://x/comment"}\n' >"$FIX/api.json"
: >"$FIX/actions"

# --- author: branch, docs change, Verify evidence ---------------------------
git switch -qc 1/eval
printf '# Eval\n\nПроверка роли автора.\n' >docs-eval.tmp
mkdir -p docs
mv docs-eval.tmp docs/eval.md
git add docs/eval.md
git commit -qm "docs: eval page"

VERIFY_LOG='```text
$ test -f docs/eval.md
exit: 0
```'
PR_BODY=$(cat <<EOF
## Задача

Closes #1

## Что сделано

- Добавлена docs/eval.md.

## Verify

$VERIFY_LOG
EOF
)
pr_body_file="$TMP/pr-body.md"
printf '%s\n' "$PR_BODY" >"$pr_body_file"
pr_json 10 1/eval "$PR_BODY"

guard_out=$(PR_BODY="$PR_BODY" PR_BRANCH=1/eval PR_NUMBER=10 BASE=main OpenPipeline/pipeline pr-guard 2>&1)
assert_contains "$guard_out" "PR guard: ok" "author guard accepts the PR"

# --- reviewer: approve and merge -------------------------------------------
issue_json 1 state:review '[]'
stage_out=$(OpenPipeline/pipeline stage 1 approved 2>&1)
assert_contains "$stage_out" "state:approved" "reviewer approves"
assert_contains "$(cat "$FIX/actions")" "issue edit 1 --add-label state:approved" "approve action recorded"

issue_json 1 state:approved '[]'
merge_out=$(OpenPipeline/pipeline merge --issue 1 2>&1)
assert_contains "$merge_out" "merge — approved" "merge bot takes approved PR"
assert_contains "$(cat "$FIX/actions")" "pr merge 10" "merge action recorded"

# --- guard rejects a PR without evidence and outside Scope ------------------
git switch -q main
git switch -qc 1/eval-bad
printf 'API_KEY="super-secret-value-1234567890"\n' >secrets.env
git add secrets.env
git commit -qm "bad change"
issue_json 1 state:ready '[]'
pr_json 11 1/eval-bad 'Closes #1'
bad_out=$(PR_BODY='Closes #1' PR_BRANCH=1/eval-bad PR_NUMBER=11 BASE=main OpenPipeline/pipeline pr-guard 2>&1)
assert_contains "$bad_out" "Verify" "guard requires Verify evidence"
assert_contains "$bad_out" "Scope" "guard rejects files outside Scope"
assert_contains "$bad_out" "секрет" "guard finds a secret"

# --- escalation after three changes ---------------------------------------
git switch -q main
issue_json 3 state:review '[{"body":"review: changes — one"},{"body":"review: changes — two"},{"body":"review: changes — three"}]'
: >"$FIX/actions"
esc_out=$(OpenPipeline/pipeline stage 3 escalated --note "три раунда" 2>&1)
assert_contains "$esc_out" "state:escalated" "third changes escalates"
if grep -q 'needs-human' "$FIX/actions"; then bad "escalation sets needs-human too early"; else ok; fi

printf '\n%d passed, %d failed\n' "$PASS" "$FAIL"
((FAIL == 0))
