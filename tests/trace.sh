#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -R OpenPipeline pipeline.config.json "$work"
cd "$work"
unset OPENPIPELINE_PUBLISH OPENPIPELINE_TRACE GH_REPO PIPELINE_CONFIG PIPELINE_ROOT
git init -q -b main
git -c user.name=test -c user.email=test@example.org commit --allow-empty -qm init
mkdir bin
export PATH="$work/bin:$PATH" FAKE_GH_DIR="$work"
cat >bin/gh <<'FAKE'
#!/usr/bin/env bash
set -eu
case "$*" in
  'api user '*) [[ ! -e offline ]] || exit 1; echo agent ;;
  'api repos/o/r/issues/7/comments?per_page=100 --paginate')
    echo '[{"id":99,"user":{"login":"other"},"body":"<!-- openpipeline:trace:v1 -->"}]'
    if [[ -e posted ]]; then jq -Rs '[{id:11,user:{login:"agent"},body:.}]' posted; fi ;;
  'api repos/o/r/issues/7/comments -f body='*) echo create >>writes; printf %s "${4#body=}" >posted ;;
  'api -X PATCH repos/o/r/issues/comments/11 -f body='*) echo update >>writes; printf %s "${6#body=}" >posted ;;
  'issue view '*|'api graphql'*) cat issue.json ;;
  'issue edit '*|'issue comment '*) true ;;
  'pr list '*) echo '[]' ;;
  *) echo "unexpected gh: $*" >&2; exit 1 ;;
esac
FAKE
chmod +x bin/gh
p() { OpenPipeline/pipeline --repo o/r "$@"; }
cat >issue.json <<'JSON'
{"number":7,"body":"### Verify\n\necho FAKE_SECRET","state":"OPEN","labels":[{"name":"state:ready"},{"name":"claim:author"}],"assignees":[]}
JSON
p --no-trace show 7 --json >/dev/null
[[ ! -e .git/openpipeline ]]
p brief 7 --role author >/dev/null
p brief 7 --role author >/dev/null
p verify --issue 7 --out proof >/dev/null
p verify --issue 7 --out proof >/dev/null
[[ ! -e writes ]]
p release 7 --note FAKE_SECRET >/dev/null
[[ $(cat writes) == create ]]
p trace 7 --publish
[[ $(cat writes) == create ]]
p release 7 >/dev/null
[[ $(cat writes) == $'create\nupdate' ]]
p --no-publish release 7 >/dev/null
touch offline
p release 7 >result 2>err
grep -q 'локально' err
[[ $(wc -l <writes) == 2 ]]
if grep -r FAKE_SECRET .git/openpipeline posted; then exit 1; fi
p trace 7 | jq -e '.repeat_verify==1 and .repeat_reads==1 and .completed==4 and .gh>0' >/dev/null
if OpenPipeline/pipeline --repo other/project trace 7 2>/dev/null; then exit 1; fi
if p stage 7 FAKE_SECRET 2>/dev/null; then exit 1; fi
if grep -r FAKE_SECRET .git/openpipeline; then exit 1; fi
log=$(find .git/openpipeline -name 7.log)
cat >>"$log" <<'LOG'
7 1800000000 1 brief reviewer none 0 1 -
7 1800000001 2 stage unknown fix 0 2 -
7 1800000015 3 brief fixer none 0 1 -
7 1800000016 3 FAKE_SECRET fixer none 0 1 -
LOG
p trace 7 --markdown >preview
if grep FAKE_SECRET preview; then exit 1; fi
p optimize | jq -e '.missing_claim==1 and .max_handoff_seconds==12 and .fixes==1 and .failures==1' >/dev/null
if p optimize --check; then exit 1; fi
echo '{"monitoring":{"batch":5}}' >pipeline.config.json
p optimize --check
if p --no-optimizer optimize --check; then exit 1; fi
echo analysis | p optimize --ack 5 --finding repeat_verify
p optimize --last | grep -q analysis
if p optimize --check; then exit 1; fi
echo '{"monitoring":{"trace":false,"publish":false}}' >pipeline.config.json
before=$(wc -l <"$log")
p show 7 --json >/dev/null
[[ $(wc -l <"$log") == "$before" ]]
p optimize | jq -e '.new_completed==0' >/dev/null
if p trace 7 --publish 2>/dev/null; then exit 1; fi
echo 'trace tests passed'
