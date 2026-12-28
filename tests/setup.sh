#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/bin"
unset PIPELINE_ROOT PIPELINE_CONFIG PIPELINE_HUMAN GH_REPO
export PATH="$work/bin:$PATH" ORCA_CLI="$work/bin/orca"
cat >"$work/bin/gh" <<'STUB'
#!/usr/bin/env bash
case "$*" in
  'auth status') [[ -z "$OFFLINE" ]] ;;
  'auth status --hostname '*) echo cached-user ;;
  'api user --jq .login') [[ -z "$OFFLINE" ]] || exit 1; printf 'demo-user\r\n' ;;
  'repo view --json defaultBranchRef'*) echo upstream-default ;;
  'repo view'*) echo example/project ;;
  'label list'*) cat .github/labels.json ;;
  'api repos/example/project/branches/main') echo '{"protected":true}' ;;
  *) exit 1 ;;
esac
STUB
chmod +x "$work/bin/gh"
git init -q -b main "$work/demo"
git -C "$work/demo" remote add origin https://github.com/example/project.git
git -C "$work/demo" symbolic-ref refs/remotes/origin/HEAD refs/remotes/origin/main
bash install.sh --target "$work/demo" --no-orca --checks local --project 'Test & demo' --human octocat --temp-slug logs --claude </dev/null >"$work/log"
grep -q 'OpenPipeline/setup.html' "$work/log"
grep -q 'Адаптеры: .* · Готово: .* · Требуют настройки:' "$work/log"
git init -q -b trunk "$work/Local Project"
bash install.sh --target "$work/Local Project" --no-orca --harness codex </dev/null >"$work/local.log"
jq -e '.human=="demo-user" and .project=="Local Project" and .default_branch=="trunk"' "$work/Local Project/OpenPipeline/pipeline.config.json" >/dev/null
(
  cd "$work/Local Project"
  bash OpenPipeline/pipeline setup --check --json >"$work/local.json" || true
  jq -e '.status.gh=="ok" and .status.remote=="optional" and .status.labels=="unknown"' "$work/local.json" >/dev/null
  git remote add origin https://github.com/example/project.git
  echo '{"human":"your-github-login","temp_slug":"my-logs","custom":123}' >OpenPipeline/pipeline.config.json
  OFFLINE=1 bash OpenPipeline/pipeline setup --html --detect
  jq -e '.human=="cached-user" and .temp_slug=="my-logs" and .custom==123' OpenPipeline/pipeline.config.json >/dev/null
  cp OpenPipeline/pipeline.config.json "$work/preserved"
  bash OpenPipeline/pipeline setup --html --detect
  cmp "$work/preserved" OpenPipeline/pipeline.config.json
)
cd "$work/demo"
p() { bash OpenPipeline/pipeline "$@"; }
file=OpenPipeline/setup.html
test -s OpenPipeline/harness/runtime/claude/agents.json
jq -e '.human=="octocat" and .temp_slug=="logs" and .default_branch=="main"' OpenPipeline/pipeline.config.json >/dev/null
grep -q 'Test &amp; demo' "$file"
[[ $(p config get checks.mode) == local ]]
p config set checks.runner_labels '["self-hosted","linux"]'
p config set monitoring.publish false
[[ $(p config get monitoring.publish) == false ]]
cp OpenPipeline/pipeline.config.json "$work/original"
if p config set checks.mode unknown 2>/dev/null || p config set checks.runner_labels '[bad]' 2>/dev/null ||
   p config set max_writers true 2>/dev/null; then exit 1; fi
cmp "$work/original" OpenPipeline/pipeline.config.json
cat >"$work/bin/codex" <<'STUB'
#!/usr/bin/env bash
if [[ "$1" == debug ]]; then
  echo '{"models":[{"visibility":"list","slug":"test-model"},{"visibility":"hide","slug":"hidden"}]}'
  exit
fi
[[ "$1 $2 $3" == "exec --model test-model" ]] || exit 1
cat >input
grep -q '"status"' input || exit 1
if grep -Eq 'octocat|Test & demo|demo-user' input; then exit 1; fi
printf '%s' "$ANSWER" >reply
STUB
chmod +x "$work/bin/codex"
cat >"$work/bin/opencode" <<'STUB'
#!/usr/bin/env bash
case "$*" in
  'models --help'|'run --help') echo '  --standalone   private server' ;;
  'models --standalone') echo demo/model ;;
  'run --standalone --model demo/model --format json '*)
    [[ "${*: -1}" == *status* ]] || exit 1
    [[ "$OPENCODE_CONFIG_CONTENT" == *'"permissions"'* ]] || exit 1
    echo '{"type":"text","part":{"text":"confirmed"}}' ;;
  *) exit 1 ;;
esac
STUB
chmod +x "$work/bin/opencode"
(
  SCRIPT_DIR="$PWD/OpenPipeline"
  source OpenPipeline/initializer/run.sh
  mkdir "$work/isolated"
  echo status >"$work/isolated/prompt"
  [[ $(initializer_models opencode live "$work/isolated") == demo/model ]]
  initializer_ask "$work/isolated" opencode demo/model
  grep -qx confirmed "$work/isolated/reply"
)
if p initialize --harness codex --model hidden; then exit 1; fi
if ANSWER='{"action":"stop"}' p initialize --harness codex --model test-model; then exit 1; fi
cmp "$work/original" OpenPipeline/pipeline.config.json
ANSWER='{"action":"initialize","next":"ready"}' p initialize --harness codex --model test-model
test -s OpenPipeline/harness/runtime/codex/author.config.toml
jq -e '.models.initializer=={harness:"codex",model:"test-model"}' OpenPipeline/pipeline.config.json >/dev/null
diff <(jq . "$work/original") <(jq 'del(.models.initializer)' OpenPipeline/pipeline.config.json)
grep -q 'id="status"' "$file"
p setup --harness antigravity --checks self-hosted
test -s OpenPipeline/harness/runtime/antigravity/agents/author.md
[[ $(p config get checks.mode) == self-hosted ]]
p setup --check --json >"$work/report" || true
jq -e '.status.protection=="ok" and .status.labels=="ok" and .status.config=="ok"' "$work/report" >/dev/null
OFFLINE=yes p setup --check --json >"$work/report" || true
jq -e '.status.gh=="unknown" and .status.labels=="unknown"' "$work/report" >/dev/null
p config set project '<script>alert("test")</script> & É'
p config set human github_pat_testsecret
jq '.webhook_url="https://invalid.example/private" | .api_token="fake-private"' OpenPipeline/pipeline.config.json >"$work/config"
cp "$work/config" OpenPipeline/pipeline.config.json
p setup --html --out preview.html
grep -q '&lt;script&gt;' preview.html
if grep -E 'https?://|<script>alert|testsecret|fake-private' preview.html; then exit 1; fi
echo 'manual' >>"$file"
p setup --html 2>"$work/notice"
grep -q 'setup --html --force' "$work/notice"
grep -qx manual "$file"
p setup --html --force
cmp preview.html "$file"
echo '{' >OpenPipeline/pipeline.config.json
if p setup --check --json >"$work/report" 2>/dev/null; then exit 1; fi
jq -e '.ok==false and .status.config=="missing"' "$work/report" >/dev/null
echo 'setup tests passed'
