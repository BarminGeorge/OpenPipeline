#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/bin"
unset PIPELINE_ROOT PIPELINE_CONFIG
export PATH="$work/bin:$PATH" ORCA_CLI="$work/bin/orca"
cat >"$work/bin/gh" <<'STUB'
#!/usr/bin/env bash
case "$*" in
  'auth status') [[ -z "$OFFLINE" ]] ;;
  'repo view'*) echo example/project ;;
  'label list'*) cat .github/labels.json ;;
  'api repos/example/project/branches/main') echo '{"protected":true}' ;;
  *) exit 1 ;;
esac
STUB
chmod +x "$work/bin/gh"
git init -q -b main "$work/demo"
printf 'Test & demo\noctocat\nmain\nlogs\nclaude\n' |
  bash install.sh --target "$work/demo" --no-orca --checks local >"$work/log"
grep -q 'OpenPipeline/setup.html' "$work/log"
cd "$work/demo"
p() { bash OpenPipeline/pipeline "$@"; }
file=OpenPipeline/setup.html
test -s .claude/agents/author.md
grep -q 'Test &amp; demo' "$file"
[[ $(p config get checks.mode) == local ]]
p config set checks.runner_labels '["self-hosted","linux"]'
p config set monitoring.publish false
[[ $(p config get monitoring.publish) == false ]]
cp pipeline.config.json "$work/original"
if p config set checks.mode unknown 2>/dev/null || p config set checks.runner_labels '[bad]' 2>/dev/null ||
   p config set max_writers true 2>/dev/null; then exit 1; fi
cmp "$work/original" pipeline.config.json
p setup --harness antigravity --checks self-hosted
test -s .agents/agents/author.md
[[ $(p config get checks.mode) == self-hosted ]]
p setup --check --json >"$work/report" || true
jq -e '.status.protection=="ok" and .status.labels=="ok" and .status.config=="ok"' "$work/report" >/dev/null
OFFLINE=yes p setup --check --json >"$work/report" || true
jq -e '.status.gh=="unknown" and .status.labels=="unknown"' "$work/report" >/dev/null
p config set project '<script>alert("test")</script> & É'
p config set human github_pat_testsecret
jq '.webhook_url="https://invalid.example/private" | .api_token="fake-private"' pipeline.config.json >"$work/config"
cp "$work/config" pipeline.config.json
p setup --html --out preview.html
grep -q '&lt;script&gt;' preview.html
if grep -E 'https?://|<script>alert|testsecret|fake-private' preview.html; then exit 1; fi
echo 'manual' >>"$file"
p setup --html 2>"$work/notice"
grep -q 'setup --html --force' "$work/notice"
grep -qx manual "$file"
p setup --html --force
cmp preview.html "$file"
echo '{' >pipeline.config.json
if p setup --check --json >"$work/report" 2>/dev/null; then exit 1; fi
jq -e '.ok==false and .status.config=="missing"' "$work/report" >/dev/null
echo 'setup tests passed'
