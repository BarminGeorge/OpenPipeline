#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
repo_root=$PWD
launcher="$PWD/bin/openpipeline"
menu_choice() (
  source OpenPipeline/initializer/wizard.sh
  wizard_tty=true
  initializer_menu 'Проверка меню' 1 'Выбери вариант.' 'Первый' 'Второй' 'Третий' >/dev/null
  printf '%s' "$wizard_choice"
)
[[ $(printf '\033[B\n' | menu_choice) == 2 ]]
[[ $(printf '\033[A\n' | menu_choice) == 3 ]]
[[ $(printf '2\n' | menu_choice) == 2 ]]

work=$(mktemp -d)
trap 'cd "$repo_root" && rm -rf "$work"' EXIT
unset PIPELINE_ROOT PIPELINE_CONFIG PIPELINE_HUMAN GH_REPO
export PATH="$work/bin:$PATH" OPENPIPELINE_SOURCE="$work/template"
export INIT_TEST_LOG="$work/github.log"
export INIT_TEST_REMOTE="$work/remote.git"
mkdir -p "$work/bin" "$OPENPIPELINE_SOURCE" "$work/MentalLab"
git init -q --bare -b main "$INIT_TEST_REMOTE"
printf 'MentalLab\n' >"$work/MentalLab/index.html"
printf 'PRIVATE_TEST_ONLY\n' >"$work/MentalLab/.env"
cp -r OpenPipeline .github install.sh pipeline.config.json "$OPENPIPELINE_SOURCE/"
git -C "$OPENPIPELINE_SOURCE" init -q -b main
git -C "$OPENPIPELINE_SOURCE" -c core.autocrlf=false add .
git -C "$OPENPIPELINE_SOURCE" -c user.name=Tests -c user.email=tests@example.com commit -qm template
cat >"$work/bin/gh" <<'STUB'
#!/usr/bin/env bash
case "$*" in
  'auth status'|'auth status --hostname github.com') ;;
  'api user --jq .login') echo demo-user ;;
  'api user --jq '*) printf 'demo-user\t123+demo-user@users.noreply.github.com\n' ;;
  'repo create demo-user/MentalLab --private --source=. --remote=origin')
    echo create-repo >>"$INIT_TEST_LOG"
    git remote add origin "$INIT_TEST_REMOTE" ;;
  'repo view --json nameWithOwner,url'*) echo demo-user/MentalLab ;;
  'repo view --json nameWithOwner'*) echo demo-user/MentalLab ;;
  'project list --owner demo-user --limit 1000 --format json') echo '{"projects":[]}' ;;
  'project create --owner demo-user --title OpenPipeline · MentalLab --format json')
    echo create-project >>"$INIT_TEST_LOG"
    echo '{"number":17}' ;;
  'project view 17 --owner demo-user --format json')
    echo '{"number":17,"id":"PVT_test","url":"https://github.com/users/demo-user/projects/17"}' ;;
  'api graphql -f id=PVT_test -f query='*)
    jq --rawfile calls "$INIT_TEST_LOG" '.fields | to_entries | map(.key as $name |
      if .key=="Status" and ($calls|contains("update-status")|not) then
        {name:.key,id:.value.id,dataType:"SINGLE_SELECT",
         options:[{id:"old-todo",name:"Todo",color:"GREEN",description:"Existing"}]}
      elif .key=="Status" or ($calls|contains("field:"+$name+"\n")) then .
      else empty end |
      if has("dataType") then . else {name:.key,id:.value.id,dataType:
        (if .value.options then "SINGLE_SELECT" elif .key=="Wave" then "NUMBER" else "TEXT" end),
        options:(.value.options // {} | to_entries | map({name:.key,id:.value,color:"GRAY",description:""}))}
      end | if .name=="Status" then .options |= map(if .name=="Todo" then .id="old-todo" else . end) else . end
    ) | {data:{node:{fields:{nodes:(. + [{}])},repositories:{nodes:
      (if $calls|contains("link-project") then [{nameWithOwner:"demo-user/MentalLab"}] else [] end)}}}}' .github/project.json.example ;;
  'api graphql --input '*)
    jq -e '.variables.input.singleSelectOptions[0]=={id:"old-todo",name:"Todo",color:"GREEN",description:"Existing"}
      and ([.variables.input.singleSelectOptions[].name]|index("Ready"))!=null' "$4" >/dev/null ||
      { cat "$4" >&2; exit 1; }
    echo update-status >>"$INIT_TEST_LOG" ;;
  'project field-create 17 --owner demo-user --name Wave --data-type NUMBER'|\
  'project field-create 17 --owner demo-user --name Branch --data-type TEXT')
    echo "field:$7" >>"$INIT_TEST_LOG" ;;
  'project field-create 17 --owner demo-user --name '*' --data-type SINGLE_SELECT --single-select-options '*)
    [[ "$7" != Wave && "$7" != Branch ]] || exit 1
    echo "field:$7" >>"$INIT_TEST_LOG" ;;
  'project link 17 --owner demo-user --repo demo-user/MentalLab') echo link-project >>"$INIT_TEST_LOG" ;;
  *) exit 1 ;;
esac
STUB
cat >"$work/bin/opencode" <<'STUB'
#!/usr/bin/env bash
case "$*" in
  '--help'|'models --help'|'run --help') echo --standalone ;;
  'models --standalone') echo demo/model ;;
  'run --standalone --model demo/model --format json '*)
    input=${*: -1}
    [[ "$input" == *'"githubProject": true'* ]] || exit 1
    echo '{"type":"text","part":{"text":"{\"action\":\"initialize\"}"}}' ;;
  '--standalone --prompt '*)
    [[ $(jq -r '.model' <<<"$OPENCODE_CONFIG_CONTENT") == demo/model ]] || exit 1
    prompt=${*: -1}
    echo "chat" >>"$INIT_TEST_LOG"
    if [[ $(jq -r '.next' OpenPipeline/.initialization.json) == 0 ]]; then
      [[ "$prompt" == *'- [ ] Создать коммит'* ]] || exit 1
      [[ "$prompt" == *'bash OpenPipeline/pipeline lint plan'* ]] || exit 1
      bash OpenPipeline/pipeline initialize --step local || exit 1
      bash OpenPipeline/pipeline initialize --step github || exit 1
      bash OpenPipeline/pipeline lint plan |
        sed '1,/JSON)/d' |
        jq -e '.guides==["https://example.org/python-style"] and
          .candidates.rust==["crates/demo/Cargo.toml"] and .candidates.typescript' >/dev/null || exit 1
      if bash OpenPipeline/pipeline config set lint.files '["../outside"]'; then exit 1; fi
      if bash OpenPipeline/pipeline config set lint.guides '["file:///tmp/style"]'; then exit 1; fi
      if bash OpenPipeline/pipeline initialize --step verify; then exit 1; fi
      printf '# Project Python style\nhttps://example.org/python-style\n' >OpenPipeline/lint.project.md
      printf 'exit 23\n' >OpenPipeline/lint.project.sh
      lint_status=0
      bash OpenPipeline/pipeline lint || lint_status=$?
      [[ "$lint_status" == 23 ]] || exit 1
      if bash OpenPipeline/pipeline initialize --step verify; then exit 1; fi
      printf 'test -f index.html && test -f .style-config\n' >OpenPipeline/lint.project.sh
      printf 'fixture config\n' >.style-config
      bash OpenPipeline/pipeline config set lint.files '[".style-config"]' || exit 1
      bash OpenPipeline/pipeline initialize --step verify || exit 1
      bash OpenPipeline/pipeline initialize --step commit || exit 1
      exit 42
    fi
    [[ "$prompt" == *'- [x] Создать коммит'* && "$prompt" == *'- [ ] Отправить коммит'* ]] || exit 1
    if bash OpenPipeline/pipeline initialize --step commit; then exit 1; fi
    bash OpenPipeline/pipeline initialize --step push ;;
  *) exit 1 ;;
esac
STUB
chmod +x "$work/bin/gh" "$work/bin/opencode"
cd "$work/MentalLab"
mkdir -p crates/demo frontend
printf '[package]\nname = "demo"\n' >crates/demo/Cargo.toml
printf 'export {};\n' >frontend/index.ts
export GIT_AUTHOR_NAME=Tests GIT_AUTHOR_EMAIL=tests@example.com
export GIT_COMMITTER_NAME=Tests GIT_COMMITTER_EMAIL=tests@example.com
export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.autocrlf GIT_CONFIG_VALUE_0=false
status=0
printf '1\n2\n2\n1\n3\n3\n7\nhttps://example.org/python-style\n8\n' |
  bash "$launcher" 'init\' --no-install >"$work/first" 2>&1 || status=$?
if [[ "$status" != 42 ]]; then cat "$work/first"; exit 1; fi
grep -q 'Codex Desktop (default)' "$work/first"
jq -e '.next==4 and .commit and .checks=="local"' OpenPipeline/.initialization.json >/dev/null
test ! -e OpenPipeline/setup.html
printf '2147483647\n' >OpenPipeline/.initialization.json.lock
bash "$launcher" init --no-install >"$work/resume" 2>&1 || { cat "$work/resume"; exit 1; }
jq -e '.next==5' OpenPipeline/.initialization.json >/dev/null
test ! -e OpenPipeline/.initialization.json.lock
jq -e '.checks.mode=="local" and .models.initializer=={harness:"opencode",model:"demo/model"}' \
  OpenPipeline/pipeline.config.json >/dev/null
jq -e '.lint=={guides:["https://example.org/python-style"],files:[".style-config"]}' \
  OpenPipeline/pipeline.config.json >/dev/null
jq -e '.number==17 and .fields.Status.options.Todo=="old-todo" and .fields.Status.options.Ready' \
  .github/project.json >/dev/null
test -s OpenPipeline/author/skills/author/SKILL.md
test -s OpenPipeline/harness/runtime/opencode.jsonc
test -s OpenPipeline/harness/runtime/codex/planner.config.toml

mkdir "$work/desktop"
export INIT_DESKTOP_LINK="$work/desktop-link"
printf '#!/usr/bin/env bash\nprintf "Darwin\\n"\n' >"$work/desktop/uname"
printf '#!/usr/bin/env bash\nprintf "%%s\\n" "$1" >"$INIT_DESKTOP_LINK"\n' >"$work/desktop/open"
chmod +x "$work/desktop/uname" "$work/desktop/open"
printf '1\n1\n8\n' | PATH="$work/desktop:$PATH" bash "$launcher" init --no-install --configure >"$work/desktop-log" 2>&1 ||
  { cat "$work/desktop-log"; exit 1; }
jq -e '.harness=="codex" and .model=="" and .next==0' OpenPipeline/.initialization.json >/dev/null
grep -q 'Открыл Codex Desktop' "$work/desktop-log"
node --input-type=module - "$INIT_DESKTOP_LINK" <<'JS'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {resolve} from 'node:path'
const url = new URL(readFileSync(process.argv[2],'utf8').trim())
assert.equal(url.protocol,'codex:')
assert.equal(url.host,'threads')
assert.equal(url.pathname,'/new')
assert.equal(resolve(url.searchParams.get('path')),process.cwd())
assert.match(url.searchParams.get('prompt'),/initialize --step local/)
assert.match(url.searchParams.get('prompt'),/0xC0000022/)
assert.match(url.searchParams.get('prompt'),/Создать коммит/)
JS

[[ $(grep -c '^create-repo$' "$INIT_TEST_LOG") == 1 ]]
[[ $(grep -c '^create-project$' "$INIT_TEST_LOG") == 1 ]]
[[ $(grep -c '^link-project$' "$INIT_TEST_LOG") == 1 ]]
[[ $(grep -c '^update-status$' "$INIT_TEST_LOG") == 1 ]]
[[ $(grep -c '^chat$' "$INIT_TEST_LOG") == 2 ]]
[[ $(git rev-list --count HEAD) == 1 ]]
[[ $(git rev-parse HEAD) == "$(git --git-dir="$INIT_TEST_REMOTE" rev-parse refs/heads/main)" ]]
git ls-files --error-unmatch index.html .style-config OpenPipeline/lint.project.sh OpenPipeline/lint.project.md >/dev/null
test -z "$(git ls-files .env OpenPipeline/.initialization.json)"
printf 'initializer tests passed\n'
