#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
bash tests/setup.sh
launcher="$PWD/bin/openpipeline"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export OPENPIPELINE_SOURCE="$work/template"
dest="$work/my project"
git init -q -b main "$OPENPIPELINE_SOURCE"
cp -R OpenPipeline .github .gitignore install.sh pipeline.config.json "$OPENPIPELINE_SOURCE/"
publish() {
  git -C "$OPENPIPELINE_SOURCE" add .
  git -C "$OPENPIPELINE_SOURCE" -c user.name=test -c user.email=test@example.org commit -qm template
}
publish
fresh="$work/new repo"
git init -q -b main "$fresh"
mkdir "$fresh/nested" "$work/stubs"
printf '#!/usr/bin/env bash\nexit 1\n' >"$work/stubs/gh"
chmod +x "$work/stubs/gh"
launch() (
  cd "$fresh/nested"
  PATH="$work/stubs:$PATH" ORCA_CLI=/bin/false bash "$launcher" "$@"
)
launch init --no-install --non-interactive --human tester
test "$(cat "$fresh/OpenPipeline/.version")" = "$(git -C "$OPENPIPELINE_SOURCE" rev-parse HEAD)"
test -s "$fresh/OpenPipeline/initializer/role.md"
launch status >"$work/current"
grep -q 'Актуальная версия' "$work/current"
grep -q 'openpipeline update' "$fresh/OpenPipeline/setup.html"
grep -q 'color-scheme:dark' "$fresh/OpenPipeline/setup.html"
if grep -q 'Как запускать проверки' "$fresh/OpenPipeline/setup.html"; then exit 1; fi
git init -q -b main "$dest"
mkdir -p "$dest/src" "$dest/.github/workflows"
echo custom > "$dest/.github/workflows/ci.yml"
echo local > "$dest/AGENTS.md"
cd "$dest/src"
bash "$OPENPIPELINE_SOURCE/OpenPipeline/update.sh" --human tester --all-harnesses --git-rules project
cd "$dest"
test -x OpenPipeline/pipeline
test -s OpenPipeline/setup.html
grep -q '  OpenPipeline/setup.html$' OpenPipeline/.managed
grep -q '  OpenPipeline/setup.template.html$' OpenPipeline/.managed
echo '<!-- my local edit -->' >>OpenPipeline/setup.html
cp OpenPipeline/setup.html "$work/edited"
test -e OpenPipeline/trace.jq
test -e OpenPipeline/optimizer/role.md
test -e .codex/optimizer.config.toml
grep -q 'optimizer/role.md' .claude/agents/optimizer.md
grep -q 'optimizer/role.md' .agents/agents/optimizer.md
jq -e '.agents.optimizer.system | contains("optimizer/role.md")' opencode.jsonc >/dev/null
test ! -e agents
test ! -e OpenPipeline/.git
test ! -e .github/workflows/template-ci.yml
grep -q 'OpenPipeline/author/skills/author/SKILL.md' .claude/skills/author/SKILL.md
grep -q 'git.project.md' OpenPipeline/rules/git.md
echo mine > OpenPipeline/rules/git.project.md
echo mine >> OpenPipeline/rules/lessons.md
cp pipeline.config.json "$work/config"
echo new >> "$OPENPIPELINE_SOURCE/OpenPipeline/README.md"
echo '<!-- new template -->' >> "$OPENPIPELINE_SOURCE/OpenPipeline/setup.template.html"
echo upstream >> "$OPENPIPELINE_SOURCE/OpenPipeline/rules/lessons.md"
echo '# new' >> "$OPENPIPELINE_SOURCE/.github/workflows/claims.yml"
publish
launch status >"$work/available"
grep -q 'Доступно обновление' "$work/available"
launch update
launch status >"$work/current"
grep -q 'Актуальная версия' "$work/current"
grep -qx new "$fresh/OpenPipeline/README.md"
OpenPipeline/pipeline update 2>"$work/notice"
grep -q 'setup --html --force' "$work/notice"
cmp OpenPipeline/setup.html "$work/edited"
grep -q 'new template' OpenPipeline/setup.template.html
grep -qx new OpenPipeline/README.md
grep -qx '# new' .github/workflows/claims.yml
grep -qx mine OpenPipeline/rules/git.project.md
grep -qx mine OpenPipeline/rules/lessons.md
grep -qx local AGENTS.md
grep -qx custom .github/workflows/ci.yml
cmp pipeline.config.json "$work/config"
git add .
OpenPipeline/pipeline update
git diff --exit-code
cmp OpenPipeline/setup.html "$work/edited"
OpenPipeline/pipeline setup --html --force
grep -q 'new template' OpenPipeline/setup.html
if grep -q 'my local edit' OpenPipeline/setup.html; then exit 1; fi
echo 'update tests passed'
