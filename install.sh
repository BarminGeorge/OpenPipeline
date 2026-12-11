#!/usr/bin/env bash
# Install the OpenPipeline template into an existing project.
#
# Usage:
#   bash install.sh --target ../my-project
#   bash install.sh --target ../my-project --project "My app" --human octocat
#   bash install.sh --target ../my-project --git-rules project
#   bash install.sh --target ../my-project --orca
#   bash install.sh --target ../my-project --no-orca
#   bash install.sh --target ../my-project --non-interactive --force --orca --webhook-url URL

set -o pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
PAYLOAD=("agents" ".github")
TEXT_SUFFIXES=" .md .sh .yml .yaml .json .jsonc .toml .ps1"
SKIP_PATHS=" agents/rules/git.md "

die() { printf 'error: %s\n' "$*" >&2; exit 1; }

ask() {
  local name="$1" default="$2" value
  if ! read -r -p "$name [$default]: " value; then
    printf '%s' "$default"; return 0
  fi
  printf '%s' "${value:-$default}"
}

escape_sed() {
  printf '%s' "$1" | sed 's/[&|\\]/\\&/g'
}

is_text() {
  local suffix="$1"
  [[ -z "$suffix" || "$TEXT_SUFFIXES" == *" .$suffix "* ]]
}

copy_file() {
  local src="$1" dst="$2" force="$3"
  if [[ -e "$dst" && "$force" != 1 ]]; then
    printf 'skip  %s\n' "$dst"; return 0
  fi
  mkdir -p "$(dirname "$dst")"
  local suffix="${src##*.}"
  [[ "$src" == *.* ]] || suffix=""
  if is_text "$suffix"; then
    sed \
      -e "s|{{PROJECT_NAME}}|$(escape_sed "$PROJECT")|g" \
      -e "s|{{PROJECT}}|$(escape_sed "$PROJECT")|g" \
      -e "s|{{HUMAN}}|$(escape_sed "$HUMAN")|g" \
      -e "s|{{DEFAULT_BRANCH}}|$(escape_sed "$BRANCH")|g" \
      -e "s|{{TEMP_SLUG}}|$(escape_sed "$TEMP_SLUG")|g" \
      -e "s|<temp_slug>|$(escape_sed "$TEMP_SLUG")|g" \
      "$src" >"$dst"
    [[ -x "$src" ]] && chmod +x "$dst"
  else
    cp -p "$src" "$dst"
  fi
  printf 'copy  %s\n' "$dst"
}

copy_entry() {
  local entry="$1" force="$2" src="$ROOT/$1" rel
  [[ -e "$src" ]] || return 0
  if [[ -f "$src" ]]; then
    copy_file "$src" "$TARGET/$entry" "$force"; return 0
  fi
  while IFS= read -r rel; do
    [[ -z "$rel" ]] && continue
    [[ "$SKIP_PATHS" == *" $rel "* ]] && continue
    case "/$rel/" in
      */__pycache__/*|*/.git/*|*/node_modules/*|*/.venv/*|*/target/*|*/dist/*|*/build/*|*/out/*) continue ;;
    esac
    copy_file "$ROOT/$rel" "$TARGET/$rel" "$force"
  done < <(cd "$ROOT" && find "$entry" -type f | sort)
}

write_git_rules() {
  local mode="$1" force="$2"
  local rules="$TARGET/agents/rules"
  mkdir -p "$rules"
  local default="$rules/git.default.md" project="$rules/git.project.md" pointer="$rules/git.md"
  if [[ "$mode" == project && ! -e "$project" && -e "$default" ]]; then
    cp -p "$default" "$project"
    printf 'write %s\n' "$project"
  fi
  if [[ "$force" == 1 || ! -e "$pointer" ]]; then
    local target_name="git.default.md"
    [[ "$mode" == project ]] && target_name="git.project.md"
    printf '# Git\n\nПравила git: [%s](%s).\n' "$target_name" "$target_name" >"$pointer"
    printf 'write %s\n' "$pointer"
  fi
}

write_config() {
  local force="$1" path="$TARGET/pipeline.config.json"
  if [[ -e "$path" && "$force" != 1 ]]; then
    printf 'skip  %s\n' "$path"; return 0
  fi
  jq --arg project "$PROJECT" --arg human "$HUMAN" --arg branch "$BRANCH" --arg slug "$TEMP_SLUG" \
    '.project = $project | .human = $human | .default_branch = $branch | .temp_slug = $slug' \
    "$ROOT/pipeline.config.json" >"$path"
  printf 'write %s\n' "$path"
}

setup_orca() {
  local non_interactive="$1" webhook="$2"
  local pipeline="$TARGET/agents/pipeline"
  [[ -f "$pipeline" ]] || return 0
  local -a args=(orca setup)
  [[ -n "$webhook" ]] && args+=(--webhook-url "$webhook")
  [[ "$non_interactive" == 1 ]] && args+=(--no-input)
  (cd "$TARGET" && bash "$pipeline" "${args[@]}")
}

main() {
  command -v jq >/dev/null 2>&1 || die "нужен jq (https://jqlang.github.io/jq/)"
  local target=""
  PROJECT=""; HUMAN=""; BRANCH=""; TEMP_SLUG="" git_rules="default"
  local force=0 non_interactive=0 orca_mode="" webhook_url=""
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --target) target="$2"; shift 2 ;;
      --project) PROJECT="$2"; shift 2 ;;
      --human) HUMAN="$2"; shift 2 ;;
      --branch) BRANCH="$2"; shift 2 ;;
      --temp-slug) TEMP_SLUG="$2"; shift 2 ;;
      --git-rules) git_rules="$2"; shift 2 ;;
      --orca) orca_mode=on; shift ;;
      --no-orca) orca_mode=off; shift ;;
      --webhook-url) webhook_url="$2"; shift 2 ;;
      --force) force=1; shift ;;
      --non-interactive) non_interactive=1; shift ;;
      -h|--help)
        sed -n '2,11p' "$ROOT/install.sh" | sed 's/^# \{0,1\}//'
        return 0 ;;
      *) die "unknown option: $1" ;;
    esac
  done
  [[ -n "$target" ]] || die "нужен --target"
  [[ "$git_rules" == default || "$git_rules" == project ]] || die "--git-rules: default или project"

  local defaults
  defaults=$(cat "$ROOT/pipeline.config.json")
  [[ -n "$PROJECT" ]] || PROJECT=$(jq -r '.project // "My project"' <<<"$defaults")
  [[ -n "$HUMAN" ]] || HUMAN=$(jq -r '.human // "your-github-login"' <<<"$defaults")
  [[ -n "$BRANCH" ]] || BRANCH=$(jq -r '.default_branch // "main"' <<<"$defaults")
  [[ -n "$TEMP_SLUG" ]] || TEMP_SLUG=$(jq -r '.temp_slug // "agent-pipeline"' <<<"$defaults")

  if [[ "$non_interactive" != 1 ]]; then
    PROJECT=$(ask "Имя проекта" "$PROJECT")
    HUMAN=$(ask "GitHub-логин человека для assignee" "$HUMAN")
    BRANCH=$(ask "Основная ветка" "$BRANCH")
    TEMP_SLUG=$(ask "Папка во временном каталоге" "$TEMP_SLUG")
  fi

  case "$target" in
    /*) TARGET="$target" ;;
    *) TARGET="$(pwd)/$target" ;;
  esac
  mkdir -p "$TARGET" || die "не удалось создать $TARGET"

  local entry
  for entry in "${PAYLOAD[@]}"; do copy_entry "$entry" "$force"; done
  write_git_rules "$git_rules" "$force"

  if [[ -f "$ROOT/.gitignore" && ! -e "$TARGET/.gitignore" ]]; then
    cp -p "$ROOT/.gitignore" "$TARGET/.gitignore"
    printf 'copy  %s\n' "$TARGET/.gitignore"
  fi
  write_config "$force"

  if [[ "$orca_mode" != off ]]; then
    local run_orca=0
    if [[ "$orca_mode" == on ]]; then
      run_orca=1
    elif [[ "$non_interactive" != 1 ]] \
        && (cd "$TARGET" && bash "$TARGET/agents/pipeline" orca check >/dev/null 2>&1); then
      run_orca=1
    fi
    if [[ "$run_orca" == 1 ]]; then
      if ! setup_orca "$non_interactive" "$webhook_url"; then
        printf 'Orca: настройка не завершена — проект установлен, но боты/webhook не подключены. Повтори: agents/pipeline orca setup.\n' >&2
      fi
    else
      printf 'Orca: пропущено — настрой вручную по agents/harness/orca.md.\n'
    fi
  fi

  printf '\nДальше:\n'
  printf '  cd %s\n' "$TARGET"
  printf '  # добавь свои инструкции для агентов под свой harness\n'
  printf '  # свои git-правила: agents/rules/git.project.md (--git-rules project)\n'
  printf '  # настрой harness по agents/harness/README.md\n'
  printf '  agents/pipeline labels --apply\n'
  printf '  agents/pipeline protect --apply   # PR + pr-guard/CI на %s\n' "${BRANCH:-main}"
  printf '  agents/pipeline check-docs\n'
}

main "$@"
