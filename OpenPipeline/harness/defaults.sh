#!/usr/bin/env bash
# Resolve only public settings. Never take a maintainer from a remote URL or git user.name.
github_login() {
  local dir=$1 login=""
  if command -v gh >/dev/null; then
    login=$(cd "$dir" && gh api user --jq .login 2>/dev/null) || login=""
    if [[ -z "$login" ]]; then
      # gh can still name the active local account when its API is offline.
      login=$(cd "$dir" && gh auth status --hostname "${GH_HOST:-github.com}" --json hosts \
        --jq '[.hosts[][] | select(.active==true) | .login][0] // empty' 2>/dev/null) || login=""
    fi
  fi
  [[ -n "$login" ]] || login=$(git -C "$dir" config --get github.user 2>/dev/null || true)
  login=${login%$'\r'}
  [[ "$login" =~ ^[a-zA-Z0-9][a-zA-Z0-9_-]{0,38}$ && "$login" != null ]] || return 1
  printf '%s' "$login"
}

project_branch() {
  local dir=$1 branch=""
  if [[ -e "$dir/.git" ]]; then
    branch=$(git -C "$dir" symbolic-ref --quiet --short refs/remotes/origin/HEAD 2>/dev/null) || branch=""
    if [[ -n "$branch" ]]; then printf '%s' "${branch#origin/}"; return; fi
    if git -C "$dir" remote get-url origin >/dev/null 2>&1; then
      branch=$(cd "$dir" && gh repo view --json defaultBranchRef --jq '.defaultBranchRef.name // empty' 2>/dev/null) || branch=""
      branch=${branch%$'\r'}
    fi
    [[ -n "$branch" ]] || branch=$(git -C "$dir" symbolic-ref --quiet --short HEAD 2>/dev/null || true)
  fi
  printf '%s' "${branch:-main}"
}

# Explicit installer arguments win. Only fill missing values and template placeholders.
project_defaults() {
  local dir=$1 file=$2
  if [[ -f "$file" ]]; then
    [[ -n "$PROJECT" ]] || PROJECT=$(jq -r '.project // empty' "$file")
    [[ -n "$HUMAN" ]] || HUMAN=$(jq -r '.human // empty' "$file")
    [[ -n "$BRANCH" ]] || BRANCH=$(jq -r '.default_branch // empty' "$file")
    [[ -n "$TEMP_SLUG" ]] || TEMP_SLUG=$(jq -r '.temp_slug // empty' "$file")
  fi
  if [[ -z "$PROJECT" || "$PROJECT" == "Your project" ]]; then PROJECT=${dir##*/}; fi
  if [[ -z "$HUMAN" || "$HUMAN" == your-github-login ]]; then
    HUMAN=${PIPELINE_HUMAN:-$(github_login "$dir" || echo your-github-login)}
  fi
  [[ -n "$BRANCH" ]] || BRANCH=$(project_branch "$dir")
  TEMP_SLUG=${TEMP_SLUG:-agent-pipeline}
}

# Keep the original file byte-for-byte when no fields need filling.
fill_project_defaults() {
  local file=$1 tmp
  [[ -f "$file" && ! -L "$file" ]] || return 1
  if jq -e 'all(.project,.human,.default_branch,.temp_slug; type=="string" and length>0)
      and .human!="your-github-login" and .project!="Your project"' "$file" >/dev/null 2>&1; then return 0; fi
  tmp=$(mktemp "$file.XXXXXX") || return 1
  if ! jq -e --arg p "$PROJECT" --arg h "$HUMAN" --arg b "$BRANCH" --arg t "$TEMP_SLUG" '
    select(type=="object") |
    .project |= (if .==null or .=="" or .=="Your project" then $p else . end) |
    .human |= (if .==null or .=="" or .=="your-github-login" then $h else . end) |
    .default_branch |= (if .==null or .=="" then $b else . end) |
    .temp_slug |= (if .==null or .=="" then $t else . end)' "$file" >"$tmp"; then
    rm -f "$tmp"; return 1
  fi
  mv "$tmp" "$file"
}
