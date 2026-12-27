#!/usr/bin/env bash
# Bootstrap from any directory inside the destination repository.
set -euo pipefail
target=$(git rev-parse --show-toplevel)
if [[ -f "$target/install.sh" && -f "$target/.github/workflows/template-ci.yml" && -f "$target/OpenPipeline/pipeline" ]]; then
  echo "Это исходный шаблон. Запустите обновление в целевом проекте." >&2
  exit 1
fi
source_url=${OPENPIPELINE_SOURCE:-https://github.com/BarminGeorge/OpenPipeline.git}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
git -c core.autocrlf=false clone --quiet --depth 1 --branch main -- "$source_url" "$work/template"
bash "$work/template/install.sh" --target "$target" --update "$@"
