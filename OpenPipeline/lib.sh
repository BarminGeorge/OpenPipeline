#!/usr/bin/env bash
# Shared helpers for OpenPipeline.  Pure parsing functions live here so the
# test suite can source this file without a GitHub token.

set -o pipefail

PIPELINE_ROOT="${PIPELINE_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
CONFIG_FILE="${PIPELINE_CONFIG:-$PIPELINE_ROOT/OpenPipeline/pipeline.config.json}"
if [[ -z "${PIPELINE_CONFIG:-}" && ! -f "$CONFIG_FILE" && -f "$PIPELINE_ROOT/pipeline.config.json" ]]; then
  CONFIG_FILE="$PIPELINE_ROOT/pipeline.config.json"
fi

DEFAULT_CONFIG='{
  "project": "Project",
  "default_branch": "main",
  "checks": { "mode": "github", "runner_labels": ["self-hosted", "linux"] },
  "lint": { "guides": [], "files": [] },
  "human": "owner",
  "temp_slug": "agent-pipeline",
  "monitoring": { "trace": true, "publish": true, "optimizer": true, "batch": 50 },
  "require_checks": true,
  "overlap_policy": "block",
  "max_writers": 0,
  "areas": ["docs", "infra", "ui", "api", "data"],
  "protected_paths": [
    "OpenPipeline/lib.sh",
    "OpenPipeline/trace.sh",
    "OpenPipeline/trace.jq",
    "OpenPipeline/pipeline",
    "OpenPipeline/update.sh",
    "install.sh",
    "pipeline.config.json",
    "OpenPipeline/pipeline.config.json"
  ],
  "protected_prefixes": [".github/workflows/"],
  "build_artifacts": ["target/", "dist/", "build/", "node_modules/", "out/"],
  "visual_proof_required_for": ["src/", "app/", "lib/", "assets/", "public/"],
  "reviewed_assets": []
}'

STATE_LABELS=(
  "state:triage" "state:ready" "state:review" "state:fix" "state:approved"
  "state:epic-final" "state:rework" "state:escalated"
)
STATE_PRIORITY=(
  "state:escalated" "state:rework" "state:epic-final" "state:approved"
  "state:review" "state:fix" "state:ready" "state:triage"
)
CLAIM_LABELS=("claim:author" "claim:reviewer" "claim:fixer")
PRIORITIES=("P0" "P1" "P2" "P3")
SIZES=("S" "M" "L")

# ---------------------------------------------------------------------------
# small utilities
# ---------------------------------------------------------------------------

die() { printf 'error: %s\n' "$*" >&2; exit 1; }
warn() { printf 'warning: %s\n' "$*" >&2; }
say() { printf '%s\n' "$*"; }

config_json() {
  command -v jq >/dev/null 2>&1 \
    || die "нужен jq (https://jqlang.github.io/jq/): без него пайплайн не читает конфиг."
  if [[ -f "$CONFIG_FILE" ]]; then
    { printf '%s\n' "$DEFAULT_CONFIG"; cat "$CONFIG_FILE"; } \
      | jq -s '.[0] * .[1]' 2>/dev/null \
      || die "pipeline.config.json: невалидный JSON"
  else
    printf '%s' "$DEFAULT_CONFIG"
  fi
}

CONFIG_JSON="$(config_json)"

CONTRACT_FILE="${PIPELINE_CONTRACT:-$PIPELINE_ROOT/OpenPipeline/contract.json}"
CONTRACT_JSON="{}"
[[ -f "$CONTRACT_FILE" ]] && CONTRACT_JSON=$(cat "$CONTRACT_FILE")

cfg() {
  jq -r --arg k "$1" 'if has($k) then .[$k] | if type == "array" then join("\n") else tostring end else empty end' <<<"$CONFIG_JSON"
}

cfg_list() {
  jq -r --arg k "$1" '.[$k] // [] | .[]' <<<"$CONFIG_JSON"
}

CLAIM_TTL_HOURS="$(cfg claim_ttl_hours)"
[[ "$CLAIM_TTL_HOURS" =~ ^[1-9][0-9]*$ ]] || CLAIM_TTL_HOURS=2
PROJECT="$(cfg project)"
DEFAULT_BRANCH="$(cfg default_branch)"
TEMP_SLUG="$(cfg temp_slug)"
AREAS="$(cfg areas)"
HUMAN="${PIPELINE_HUMAN:-${HUMAN:-$(cfg human)}}"
REQUIRE_CHECKS=$(jq -r '.require_checks' <<<"$CONFIG_JSON")
[[ -n "$REQUIRE_CHECKS" ]] || REQUIRE_CHECKS=true
mapfile -t PROTECTED_PATHS < <(cfg_list protected_paths)
PROTECTED_PATHS+=(OpenPipeline/trace.sh OpenPipeline/trace.jq OpenPipeline/harness/setup.sh OpenPipeline/harness/defaults.sh OpenPipeline/harness/adapters.sh OpenPipeline/setup.template.html OpenPipeline/initializer/run.sh OpenPipeline/initializer/plan.md OpenPipeline/initializer/github.sh)
PROTECTED_PATHS+=(OpenPipeline/pipeline OpenPipeline/lib.sh OpenPipeline/update.sh OpenPipeline/pipeline.config.json)
PROTECTED_PATHS+=(OpenPipeline/dispatch.sh OpenPipeline/dispatch.py)
PROTECTED_PATHS+=(OpenPipeline/initializer/session.sh OpenPipeline/initializer/chat.md OpenPipeline/initializer/steps.md OpenPipeline/initializer/wizard.sh OpenPipeline/initializer/desktop.ps1)
PROTECTED_PATHS+=(OpenPipeline/lint.project.sh OpenPipeline/lint.project.md)
mapfile -t PROTECTED_PREFIXES < <(cfg_list protected_prefixes)
PROTECTED_PREFIXES+=(OpenPipeline/lint/)
mapfile -t BUILD_ARTIFACTS < <(cfg_list build_artifacts)
mapfile -t VISUAL_PROOF_REQUIRED_FOR < <(cfg_list visual_proof_required_for)
mapfile -t REVIEWED_ASSETS < <(cfg_list reviewed_assets)

iso_now() { date -u +%Y-%m-%dT%H:%M:%S+00:00; }

epoch_of() {
  local value="$1" out clean
  [[ -n "$value" ]] || return 0
  # GNU date (Linux, Git Bash).
  out=$(date -u -d "$value" +%s 2>/dev/null) && { printf '%s\n' "$out"; return 0; }
  # BSD date (macOS): strip fractional seconds and the trailing Z.
  clean="${value%%.*}"
  clean="${clean%Z}"
  out=$(date -u -j -f "%Y-%m-%dT%H:%M:%S" "$clean" +%s 2>/dev/null) \
    && { printf '%s\n' "$out"; return 0; }
  # Last resort for stripped-down images without GNU or BSD date.
  if command -v python3 >/dev/null 2>&1; then
    python3 -c 'import datetime,sys
s=sys.argv[1].replace("Z","+00:00")
print(int(datetime.datetime.fromisoformat(s).timestamp()))' "$value" 2>/dev/null || true
  fi
}

iso_of_epoch() {
  local value="$1" out
  [[ -n "$value" ]] || return 0
  out=$(date -u -d "@$value" +%Y-%m-%dT%H:%M:%S+00:00 2>/dev/null) \
    && { printf '%s\n' "$out"; return 0; }
  out=$(date -u -r "$value" +%Y-%m-%dT%H:%M:%S+00:00 2>/dev/null) \
    && { printf '%s\n' "$out"; return 0; }
  command -v python3 >/dev/null 2>&1 \
    && python3 -c 'import datetime,sys; print(datetime.datetime.fromtimestamp(int(sys.argv[1]), datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00"))' "$value" 2>/dev/null \
    || true
}

# Trim leading/trailing blank lines.
trim_blank() {
  awk 'NF { started = 1 } started { print }' | awk '
    { line[NR] = $0 }
    END {
      last = 0
      for (i = NR; i >= 1; i--) if (line[i] ~ /[^ \t]/) { last = i; break }
      for (i = 1; i <= last; i++) print line[i]
    }'
}

strip_html_comments() {
  awk '
    {
      line = $0; out = ""
      while (1) {
        if (inside) {
          p = index(line, "-->")
          if (p == 0) { line = ""; break }
          line = substr(line, p + 3); inside = 0
        }
        p = index(line, "<!--")
        if (p == 0) { out = out line; break }
        out = out substr(line, 1, p - 1)
        line = substr(line, p + 4); inside = 1
      }
      print out
    }'
}

# section BODY "Goal" "Цель" ...  -> section text, lowercased heading match.
section() {
  local body="$1"; shift
  local names
  names=$(printf '%s\n' "$@")
  printf '%s\n' "$body" | NAMES="$names" awk '
    BEGIN {
      n = split(ENVIRON["NAMES"], a, "\n")
      for (i = 1; i <= n; i++) want[tolower(a[i])] = 1
      cur = ""; out = 0; buf = ""
    }
    /^###[ \t]+/ {
      if (cur != "" && out) print buf
      h = $0
      sub(/^###[ \t]+/, "", h)
      sub(/[ \t]+$/, "", h)
      h = tolower(h)
      cur = h; buf = ""; out = (h in want)
      next
    }
    { if (out) buf = (buf == "" ? $0 : buf "\n" $0) }
    END { if (cur != "" && out) print buf }
  ' | strip_html_comments | trim_blank
}

compact_issue() {
  grep -Eq '^###[[:blank:]]+(Проблема|Задача|Ожидаемый Scope)[[:space:]]*$' <<<"$1"
}

verify_lines() {
  local body="$1" commands
  if compact_issue "$body"; then
    commands=$(section_key "$body" acceptance | awk '
      /^[[:blank:]]*```bash[[:blank:]]+verify[[:blank:]]*$/ && !fence { fence = 1; next }
      /^[[:blank:]]*```[[:blank:]]*$/ && fence { fence = 0; print block; block = ""; next }
      fence { block = block $0 "\n" }
    ')
  else
    commands=$(section_key "$body" verify)
  fi
  while IFS= read -r line; do
    [[ "$line" == *'```'* ]] && continue
    line="${line#"${line%%[![:space:]]*}"}"
    line="${line%"${line##*[![:space:]]}"}"
    line="${line#\`}"; line="${line%\`}"
    [[ -n "$line" ]] && printf '%s\n' "$line"
  done <<<"$commands"
}

# section between any H2/H3 heading, case-insensitive.
section_any() {
  local body="$1"; shift
  local names
  names=$(printf '%s\n' "$@")
  printf '%s\n' "$body" | NAMES="$names" awk '
    BEGIN {
      n = split(ENVIRON["NAMES"], a, "\n")
      for (i = 1; i <= n; i++) want[tolower(a[i])] = 1
      cur = ""; out = 0; buf = ""
    }
    /^#{2,3}[ \t]+/ {
      if (cur != "" && out) print buf
      h = $0
      sub(/^#{2,3}[ \t]+/, "", h)
      sub(/[ \t]+$/, "", h)
      h = tolower(h)
      cur = h; buf = ""; out = (h in want)
      next
    }
    { if (out) buf = (buf == "" ? $0 : buf "\n" $0) }
    END { if (cur != "" && out) print buf }
  ' | strip_html_comments | trim_blank
}

contract_aliases() {
  jq -r --arg k "$1" '.sections[$k] // [] | .[]' <<<"$CONTRACT_JSON" | sed $'s/\r*$//'
}

section_key() {
  local body="$1" key="$2"
  local -a names=()
  mapfile -t names < <(contract_aliases "$key")
  ((${#names[@]})) || return 0
  section "$body" "${names[@]}"
}

contract_required() {
  local kind="${1:-task}"
  jq -r --arg k "$kind" '.required[$k] // [] | .[]' <<<"$CONTRACT_JSON" | sed $'s/\r*$//'
}

# New issue forms identify the type through the title prefix.
task_type_spec() {
  jq -c --arg type "$1" '.task_types[$type] // empty' <<<"$CONTRACT_JSON"
}

# Existing issues with the old proof field keep their acceptance contract.
legacy_proof_contract() {
  ! compact_issue "$1" && [[ -z "$(section_key "$1" evidence)" && -n "$(section_key "$1" visual_proof)" ]]
}

# contract_errors BODY IS_EPIC [TITLE [NATIVE_TYPE]] -> one line per issue field.
contract_errors() {
  local body="$1" is_epic="$2" title="${3:-}" native="${4:-}" key kind=task spec field
  [[ "$is_epic" == 1 ]] && kind=epic
  local legacy=0
  if compact_issue "$body"; then kind=compact; fi
  legacy_proof_contract "$body" && legacy=1
  while IFS= read -r key; do
    [[ -z "$key" ]] && continue
    if [[ "$key" == evidence && "$legacy" == 1 ]]; then continue; fi
    [[ -n "$(section_key "$body" "$key")" ]] || printf '%s\n' "$key"
  done < <(contract_required "$kind")
  if [[ "$is_epic" == 1 || "$legacy" == 1 ]]; then return 0; fi
  local type="${title%%:*}"
  spec=$(task_type_spec "$type")
  if [[ -z "$spec" || ! "$title" =~ ^[a-z]+:[[:space:]]+[^[:space:]] ]]; then
    printf '%s\n' 'заголовок <тип>: <результат> (feature, bug, perf, refactor, docs, test, chore)'
    return 0
  fi
  if [[ -n "$(task_type_spec "${native,,}")" && "${native,,}" != "$type" ]]; then
    printf '%s\n' 'тип GitHub совпадает с префиксом заголовка'
  fi
  [[ "$kind" == compact ]] && return 0
  field=$(jq -r '.issue_field' <<<"$spec" | sed $'s/\r*$//')
  [[ -n "$(section "$body" "$field")" ]] || printf '%s\n' "$field"
}

# The guard checks PR metadata. The reviewer verifies the artifacts and results.
task_pr_errors() {
  local body="$1" title="$2" type="$3" compact="${4:-0}" spec prefix text key rule value
  body=${body//$'\r'/}
  if [[ "$compact" == 1 && -z "$(section_any "$body" "Что сделано")" ]]; then
    printf 'В PR заполни раздел «Что сделано».\n'
  fi
  text=$(section_any "$body" "Доказательство" Evidence)
  if [[ "$type" == epic ]]; then
    [[ -n "$text" ]] || printf '%s\n' 'Добавь итоговую приёмку в раздел «Доказательство».'
    return 0
  fi
  spec=$(task_type_spec "$type")
  [[ -n "$spec" ]] || return 0
  prefix=$(jq -r '.pr_prefix' <<<"$spec" | sed $'s/\r*$//')
  local pattern="^${prefix}"'\([[:alnum:]_./-]+\):[[:space:]]+[^[:space:]]'
  [[ "$title" =~ $pattern ]] || printf 'Заголовок PR должен быть в формате %s(<area>): <результат>.\n' "$prefix"
  while IFS=$'\t' read -r key rule; do
    value=$(awk -v key="$key: " '
      /^[[:space:]]*~~~|^[[:space:]]*```/ { fence = !fence; next }
      !fence {
        sub(/^[[:space:]]*(-[[:space:]]+)?/, "")
        if (index($0, key) == 1) {
          line = substr($0, length(key) + 1)
          sub(/^[[:space:]]+/, "", line)
          sub(/[[:space:]]+$/, "", line)
          count++
        }
      }
      END { if (count == 1) print line }
    ' <<<"$text")
    case "$rule" in
      url)
        local url_pattern='^https?://[[:alnum:]][^[:space:]<>]*$'
        [[ "$value" =~ $url_pattern ]] && continue
        printf 'В разделе «Доказательство» добавь %s: <URL артефакта>.\n' "$key" ;;
      pass)
        [[ "$value" == PASS ]] && continue
        printf 'В разделе «Доказательство» требуется %s: PASS.\n' "$key" ;;
      text)
        [[ -n "$value" && "$value" != '<'* && "$value" != '-' ]] && continue
        printf 'В разделе «Доказательство» заполни %s: <результат>.\n' "$key" ;;
    esac
  done < <(jq -r --arg compact "$compact" '
    .compact_pr_fields as $fields
    | .pr_evidence | to_entries[]
    | select($compact != "1" or $fields == null or (.key as $key | $fields | index($key) != null))
    | [.key,.value] | @tsv' <<<"$spec" | sed $'s/\r*$//')
}

# verify_evidence PR_BODY -> empty when evidence exists, otherwise a failure text.
verify_evidence() {
  local body="$1" compact="${2:-0}" text fenced
  body=${body//$'\r'/}
  text=$(section_any "$body" "Verify" "Проверка")
  if [[ "$compact" == 1 ]]; then
    [[ -n "$text" ]] || text=$(section_any "$body" "Доказательство" Evidence)
    if grep -Eq '^commit:[[:space:]]+[[:xdigit:]]+' <<<"$text" &&
       grep -Eq '^exit:[[:space:]]+0[[:space:]]*$' <<<"$text" &&
       ! grep -Eq '^exit:[[:space:]]+[1-9][0-9]*' <<<"$text"; then
      return 0
    fi
    if grep -qiE '^[[:space:]]*(-[[:space:]]+)?(лог|log):[[:space:]]*https?://' <<<"$text"; then return 0; fi
    printf 'Приложи в раздел «Доказательство» успешный лог проверки с SHA или ссылку «Log: https://…».\n'
    return 0
  fi
  if [[ -z "$text" ]]; then
    printf 'В PR нет секции `Verify`: добавь команды, результат и ссылку на лог.\n'
    return 0
  fi
  fenced=$(awk '
    /^[[:space:]]*```/ { fence = !fence; next }
    fence { print }
  ' <<<"$text")
  if [[ -n "$fenced" ]]; then
    if grep -qiE 'вставь|todo|placeholder|^[[:space:]]*$' <<<"$fenced" \
       && ! grep -qE 'exit|OK|PASS|passed|failed|[0-9]+ (passed|failed)' <<<"$fenced"; then
      printf 'В `Verify` только заглушка: вставь команды и результат.\n'
      return 0
    fi
    return 0
  fi
  if grep -qiE '(verify|лог|log)[^[:space:]]*:[[:space:]]*(https?://|[^[:space:]]+\.(log|txt|md))' <<<"$text"; then
    return 0
  fi
  printf 'В `Verify` нет ни fenced-лога, ни ссылки на лог.\n'
}

parse_scope() {
  awk '
    {
      line = $0
      sub(/^[ \t]+/, "", line); sub(/[ \t]+$/, "", line)
    }
    line == "" || line ~ /^#/ || line ~ /^>/ || line ~ /^<!--/ { next }
    {
      sub(/^[-*+][ \t]+/, "", line)
      gsub(/^`+/, "", line); gsub(/`+$/, "", line)
      sub(/^[ \t]+/, "", line); sub(/[ \t]+$/, "", line)
    }
    line == "" || line ~ / / { next }
    { sub(/\/+$/, "", line); print line }'
}

parse_depends() {
  { grep -oE '[0-9]+' <<<"$1" || true; } | sort -n -u
}

lines_of() {
  printf '%s\n' "$1" | awk 'length($0) > 0'
}

label_value() {
  local labels="$1" prefix="$2" label
  while IFS= read -r label; do
    [[ -z "$label" ]] && continue
    if [[ "$label" == "$prefix"* ]]; then
      printf '%s\n' "${label#*:}"
      return 0
    fi
  done <<<"$labels"
  return 1
}

state_of() {
  local labels="$1" state
  for state in "${STATE_PRIORITY[@]}"; do
    grep -Fxq "$state" <<<"$labels" && { printf '%s\n' "$state"; return 0; }
  done
  state=$(grep -m1 '^state:' <<<"$labels" || true)
  printf '%s\n' "${state:-state:triage}"
}

claim_label() {
  grep -m1 '^claim:' <<<"$1" || true
}

claim_role() {
  local label
  label=$(claim_label "$1")
  [[ -n "$label" ]] && printf '%s\n' "${label#*:}"
}

visual_mode() {
  local raw
  raw=$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]' | sed 's/^[[:space:]]*//')
  case "$raw" in
    none*) printf 'none\n' ;;
    "covered by epic"*) printf 'covered\n' ;;
    *) printf 'visual\n' ;;
  esac
}

normalize_choice() {
  local value="$1" allowed="$2" default="$3" line option
  line=$(printf '%s\n' "$value" | awk 'NF { print; exit }')
  line=$(printf '%s' "$line" | sed 's/^[[:space:]]*//; s/[[:space:]]*$//')
  while IFS= read -r option; do
    [[ -z "$option" ]] && continue
    if [[ "${line,,}" == "${option,,}" ]]; then printf '%s\n' "$option"; return 0; fi
  done <<<"$allowed"
  printf '%s\n' "$default"
}

choice_from_sections() {
  local body="$1" allowed="$2" default="$3"; shift 3
  normalize_choice "$(section "$body" "$@")" "$allowed" "$default"
}

allowed() {
  local path="$1" pattern base; shift
  for pattern in "$@"; do
    [[ -z "$pattern" ]] && continue
    [[ "$path" == "$pattern" || "$path" == "$pattern"/* ]] && return 0
    if [[ "$pattern" == *'*'* ]]; then
      [[ "$path" == $pattern ]] && return 0
    fi
  done
  return 1
}

paths_overlap() {
  local left="$1" right="$2" a b
  while IFS= read -r a; do
    [[ -z "$a" ]] && continue
    while IFS= read -r b; do
      [[ -z "$b" ]] && continue
      [[ "$a" == "$b" || "$a" == "$b"/* || "$b" == "$a"/* ]] && return 0
    done <<<"$right"
  done <<<"$left"
  return 1
}

matches_any() {
  local path="$1" pattern base; shift
  for pattern in "$@"; do
    [[ -z "$pattern" ]] && continue
    base="${pattern%/}"
    [[ "$path" == "$base" || "$path" == "$base"/* ]] && return 0
    [[ "$path" == $pattern || "$path" == "$base"/** ]] && return 0
  done
  return 1
}

# ---------------------------------------------------------------------------
# scope / guard helpers
# ---------------------------------------------------------------------------

branch_issue() {
  local branch="$1"
  if [[ "$branch" =~ ^(agent/)?([0-9]+)[/-].+$ ]]; then
    printf '%s\n' "${BASH_REMATCH[2]}"
  fi
}

is_epic_branch() {
  local number="$1" branch="$2"
  [[ "$branch" =~ ^epic/"$number"(-|$) ]]
}

linked_issue() {
  local match
  match=$(grep -oiE '(close[sd]?|fix(e[sd])?|resolve[sd]?)[[:space:]]*#[0-9]+' <<<"$1" | head -1 || true)
  [[ -n "$match" ]] && printf '%s\n' "${match##*#}"
}

deviation_reason() {
  local text start
  start=$(grep -nE '^#{2,3}[[:space:]]*([Ss]cope [Cc]hanges|[Ии]зменения [Ss]cope|[Оо]тклонения [Ss]cope)[[:space:]]*$' <<<"$1" | head -1 | cut -d: -f1)
  [[ -z "$start" ]] && return 0
  text=$(tail -n "+$((start + 1))" <<<"$1" | awk '/^#{1,3}[[:space:]]/ { exit } { print }' \
    | strip_html_comments | tr '\n' ' ')
  text=$(printf '%s' "$text" | tr -s '[:space:]' ' ' | sed 's/^ //; s/ $//')
  text=$(printf '%s' "$text" | sed 's/^[`*_ —–-]*//; s/[`*_ —–-]*$//')
  case "${text,,}" in
    ""|"-"|"—"|"–"|"нет"|"no"|"none"|"n/a") return 0 ;;
  esac
  printf '%s\n' "$text"
}

is_protected() {
  local path="$1" item
  for item in "${PROTECTED_PATHS[@]}"; do
    [[ "$path" == "$item" ]] && return 0
  done
  for item in "${PROTECTED_PREFIXES[@]}"; do
    [[ -n "$item" && "$path" == "$item"* ]] && return 0
  done
  return 1
}

is_build_artifact() { matches_any "$1" "${BUILD_ARTIFACTS[@]}"; }

is_reviewed_asset() {
  local path="${1,,}"
  matches_any "$path" "${REVIEWED_ASSETS[@]}" || return 1
  case "$path" in
    *.png|*.jpg|*.jpeg|*.gif|*.webp|*.glb|*.ogg|*.wav) return 0 ;;
  esac
  return 1
}

added_assets() {
  local status path lower
  while IFS=$'\t' read -r status path; do
    [[ "$status" == "A" ]] || continue
    lower="${path,,}"
    case "$lower" in
      *.png|*.jpg|*.jpeg|*.gif|*.webp|*.ico|*.bmp|*.tiff|*.glb|*.zip|*.7z|*.tar|*.gz|*.tgz|*.exe|*.dll|*.so|*.dylib|*.bin|*.dat|*.woff|*.woff2|*.ttf|*.otf|*.pdf|*.mp3|*.ogg|*.wav|*.mp4|*.webm)
        is_reviewed_asset "$path" || printf 'Добавлен внешний ассет: `%s`\n' "$path"
        ;;
    esac
  done <<<"$1"
}

scan_secrets() {
  local line lower
  while IFS= read -r line; do
    [[ "$line" == +* && "$line" != +++* ]] || continue
    lower="${line,,}"
    if [[ "$line" =~ -----BEGIN\ (RSA\ |EC\ |OPENSSH\ |DSA\ |PGP\ )?PRIVATE\ KEY----- ]]; then
      printf 'Похоже на секрет в diff (private key); значение не выводится.\n'
    elif [[ "$line" =~ AKIA[0-9A-Z]{16} ]]; then
      printf 'Похоже на секрет в diff (AWS access key); значение не выводится.\n'
    elif [[ "$line" =~ gh[pousr]_[A-Za-z0-9]{30,} ]]; then
      printf 'Похоже на секрет в diff (GitHub token); значение не выводится.\n'
    elif [[ "$line" =~ github_pat_[A-Za-z0-9_]{20,} ]]; then
      printf 'Похоже на секрет в diff (GitHub fine-grained token); значение не выводится.\n'
    elif [[ "$line" =~ sk-[A-Za-z0-9]{20,} ]]; then
      printf 'Похоже на секрет в diff (OpenAI key); значение не выводится.\n'
    elif [[ "$line" =~ xox[baprs]-[A-Za-z0-9-]{10,} ]]; then
      printf 'Похоже на секрет в diff (Slack token); значение не выводится.\n'
    elif [[ "$lower" =~ (api[_-]?key|secret|token|password)[[:space:]]*[:=][[:space:]]*[\'\"][^\'\"]{20,}[\'\"] ]]; then
      printf 'Похоже на секрет в diff (credential assignment); значение не выводится.\n'
    fi
  done <<<"$1"
}

none_violations() {
  local proof="$1" entries="$2" status path first
  first=$(printf '%s' "$proof" | sed 's/^[[:space:]`*_]*//' | tr '[:upper:]' '[:lower:]')
  [[ "$first" == none* ]] || return 0
  while IFS=$'\t' read -r status path; do
    [[ -z "$path" ]] && continue
    if matches_any "$path" "${VISUAL_PROOF_REQUIRED_FOR[@]}"; then
      printf '`Visual proof: none` при изменении кода/ассета: `%s`\n' "$path"
    fi
  done <<<"$entries"
}

# ---------------------------------------------------------------------------
# table helpers (epic table)
# ---------------------------------------------------------------------------

escape_cell() {
  printf '%s' "$1" | tr '\n' ' ' | sed 's/|/\\|/g' \
    | sed 's/^[[:space:]]*//; s/[[:space:]]*$//'
}

extract_inner_table() {
  awk '/^[[:space:]]*\|/ { sub(/^[[:space:]]+/, ""); print }'
}

parse_table_notes() {
  local table="$1"
  printf '%s\n' "$table" | NOTE_TABLE="$table" awk '
    function split_row(line, arr,   s, n, i, c, cur, esc) {
      sub(/^[ \t]*\|/, "", line); sub(/\|[ \t]*$/, "", line)
      n = 0; cur = ""; esc = 0
      for (i = 1; i <= length(line); i++) {
        c = substr(line, i, 1)
        if (esc) { cur = cur c; esc = 0 }
        else if (c == "\\") { cur = cur c; esc = 1 }
        else if (c == "|") { arr[++n] = cur; cur = "" }
        else cur = cur c
      }
      arr[++n] = cur
      for (i = 1; i <= n; i++) {
        gsub(/^[ \t]+|[ \t]+$/, "", arr[i])
        gsub(/\\\|/, "|", arr[i])
      }
      return n
    }
    /^[ \t]*\|/ {
      n = split_row($0, cells)
      head = cells[1]; sub(/^#/, "", head); gsub(/^[ \t]+|[ \t]+$/, "", head)
      if (head ~ /^[0-9]+$/) print head "\t" cells[n]
    }'
}

# Returns non-zero when the row is not in the table.
update_table_note() {
  local table="$1" issue="$2" note="$3"
  NOTE_ISSUE="$issue" NOTE_TEXT="$(escape_cell "$note")" awk '
    function split_row(line, arr,   s, n, i, c, cur, esc) {
      sub(/^[ \t]*\|/, "", line); sub(/\|[ \t]*$/, "", line)
      n = 0; cur = ""; esc = 0
      for (i = 1; i <= length(line); i++) {
        c = substr(line, i, 1)
        if (esc) { cur = cur c; esc = 0 }
        else if (c == "\\") { cur = cur c; esc = 1 }
        else if (c == "|") { arr[++n] = cur; cur = "" }
        else cur = cur c
      }
      arr[++n] = cur
      for (i = 1; i <= n; i++) {
        gsub(/^[ \t]+|[ \t]+$/, "", arr[i])
        gsub(/\\\|/, "|", arr[i])
      }
      return n
    }
    {
      line = $0
      if (line ~ /^[ \t]*\|/) {
        n = split_row(line, cells)
        head = cells[1]; sub(/^#/, "", head); gsub(/^[ \t]+|[ \t]+$/, "", head)
        if (head == ENVIRON["NOTE_ISSUE"] && n >= 2) {
          cells[n] = ENVIRON["NOTE_TEXT"]
          line = "|"
          for (i = 1; i <= n; i++) line = line " " cells[i] " |"
          found = 1
        }
      }
      print line
    }
    END { if (!found) exit 3 }' <<<"$table"
  return $?
}

# ---------------------------------------------------------------------------
# merge helpers
# ---------------------------------------------------------------------------

checks_state() {
  local rows status conclusion
  rows=$(jq -r '(.statusCheckRollup // [])[] | [(.status // .state // ""), (.conclusion // "")] | @tsv' <<<"$1")
  # Нет checks — это не «зелено»: CI мог не запуститься. Merge ждёт, если
  # проекта не отключил проверки явно (`require_checks: false`).
  [[ -n "$(printf '%s' "$rows" | tr -d '[:space:]')" ]] || {
    if [[ "$REQUIRE_CHECKS" == false || "$REQUIRE_CHECKS" == 0 ]]; then
      printf 'ok\n'
    else
      printf 'pending\n'
    fi
    return 0
  }
  while IFS=$'\t' read -r status conclusion; do
    [[ -z "$status$conclusion" ]] && continue
    case "${status^^}" in
      PENDING|IN_PROGRESS|QUEUED|EXPECTED|WAITING|REQUESTED) printf 'pending\n'; return 0 ;;
    esac
    case "${status^^}" in
      FAILURE|CANCELLED|TIMED_OUT|ACTION_REQUIRED|ERROR|STARTUP_FAILURE) printf 'failed\n'; return 0 ;;
    esac
    case "${conclusion^^}" in
      FAILURE|CANCELLED|TIMED_OUT|ACTION_REQUIRED|ERROR|STARTUP_FAILURE) printf 'failed\n'; return 0 ;;
    esac
  done <<<"$rows"
  printf 'ok\n'
}

# merge_decision STATE NEEDS_HUMAN VISUAL FINAL_PR MERGEABLE CHECKS DRAFT
merge_decision() {
  local state="$1" needs_human="$2" visual="$3" final_pr="$4"
  local mergeable="$5" checks="$6" draft="$7"
  if [[ "$needs_human" == 1 ]]; then printf 'skip\tneeds-human already set\n'; return; fi
  if [[ "$state" != "state:approved" ]]; then printf 'skip\tnot approved: %s\n' "$state"; return; fi
  if [[ "$draft" == 1 ]]; then printf 'skip\tPR is a draft\n'; return; fi
  if [[ "$final_pr" == 1 ]]; then printf 'human\tfinal epic PR is merged by a human\n'; return; fi
  if [[ "${mergeable^^}" == CONFLICTING ]]; then
    printf 'fix\tmerge conflict: rebase on base branch\n'; return
  fi
  if [[ "$mergeable" != "MERGEABLE" ]]; then printf 'skip\tnot mergeable: %s\n' "$mergeable"; return; fi
  if [[ "$checks" == failed ]]; then printf 'human\tchecks are red\n'; return; fi
  if [[ "$checks" == pending ]]; then printf 'skip\tchecks are pending\n'; return; fi
  if [[ "$visual" == visual ]]; then printf 'human\tvisual proof is reviewed by a human\n'; return; fi
  printf 'merge\tapproved, mergeable and green\n'
}

# ---------------------------------------------------------------------------
# state machine rules
# ---------------------------------------------------------------------------

RULES_FILE="${PIPELINE_ROOT}/OpenPipeline/rules/state-machine.json"
RULES_START='<!-- pipeline:rules:start -->'
RULES_END='<!-- pipeline:rules:end -->'

rules_render() {
  [[ -f "$RULES_FILE" ]] || { printf 'error: нет %s\n' "$RULES_FILE" >&2; return 1; }
  jq -r '
    "## Состояния\n\n| метка | смысл | кто ставит |\n|---|---|---|",
    (.states[] | "| `\(.label)` | \(.meaning) | \(.by) |"),
    "",
    "## Переходы\n\n```text",
    (.transitions[] | "\(.from) --\(.by)--> \(.to)"),
    "```",
    "",
    "## Триггеры\n\n| событие | запускает | что делает |\n|---|---|---|",
    (.triggers[] | "| \(.event) | \(.role) | \(.action) |")
  ' "$RULES_FILE"
}

rules_block() {
  local file="$1"
  awk -v start="$RULES_START" -v end="$RULES_END" '
    $0 == start { inside = 1; next }
    $0 == end { inside = 0; next }
    inside { print }
  ' "$file"
}

# ---------------------------------------------------------------------------
# misc presentation
# ---------------------------------------------------------------------------

json_lines_array() {
  jq -R -s 'split("\n") | map(select(length > 0))' <<<"$1"
}

cell() { printf '%s' "$1" | tr '\n' ' ' | tr -s '[:space:]' ' ' | sed 's/|/\\|/g; s/^ //; s/ $//'; }

short() {
  local value="$1" limit="${2:-90}"
  value=$(cell "$value")
  if ((${#value} > limit)); then
    value="${value:0:$((limit - 1))}"
    value="${value%"${value##*[![:space:]]}"}…"
  fi
  printf '%s\n' "$value"
}

one_line() {
  awk '
    {
      line = $0
      sub(/^[[:space:]#>*+-]+/, "", line)
      if (line != "") { print line; exit }
    }' <<<"$1" | sed 's/[`*_\[\]()]//g'
}

suggest_branch() {
  local number="$1" title="$2" slug
  slug=$(printf '%s' "$title" | tr '[:upper:]' '[:lower:]' | sed -E 's/[^a-z0-9]+/-/g; s/^-+//; s/-+$//')
  slug="${slug:0:40}"
  slug="${slug%-}"
  if [[ -n "$slug" ]]; then printf '%s/%s\n' "$number" "$slug"
  else printf '%s\n' "$number"; fi
}

# ---------------------------------------------------------------------------
# skill and role lint
# ---------------------------------------------------------------------------

# skill_lint FILE -> lines describing problems; exit 1 on problems.
skill_lint() {
  local file="$1" block name desc errors=0
  block=$(awk '
    NR == 1 && /^---[[:space:]]*$/ { fm = 1; next }
    fm && /^---[[:space:]]*$/ { exit }
    fm { print }' "$file")
  name=$(printf '%s\n' "$block" | sed -n 's/^name:[[:space:]]*//p' | head -1)
  desc=$(printf '%s\n' "$block" | sed -n 's/^description:[[:space:]]*//p' | head -1)
  [[ -n "$name" ]] || { printf '%s: нет name во frontmatter\n' "$file"; errors=1; }
  [[ -n "$desc" ]] || { printf '%s: нет description во frontmatter\n' "$file"; errors=1; }
  [[ "$desc" == *"Используй, когда"* ]] \
    || { printf '%s: description без «Используй, когда»\n' "$file"; errors=1; }
  [[ "$desc" == *"Не используй, когда"* ]] \
    || { printf '%s: description без «Не используй, когда»\n' "$file"; errors=1; }
  if grep -Eq '^#{1,6}[[:space:]]+Когда не использовать([[:space:]#:]|$)' "$file"; then
    printf '%s: перенеси условия выбора скилла из заголовка в description\n' "$file"
    errors=1
  fi
  if grep -q '\$env:' "$file"; then
    printf '%s: PowerShell-путь `$env:` в скилле; используй ${TMPDIR:-/tmp}\n' "$file"
    errors=1
  fi
  return "$errors"
}

role_lint() {
  local file="$1"
  if ! grep -q 'agent-pipeline.md#данные-и-инструкции' "$file"; then
    printf '%s: нет ссылки на раздел «Данные и инструкции»\n' "$file"
    return 1
  fi
  return 0
}

# ---------------------------------------------------------------------------
# task parsing
# ---------------------------------------------------------------------------

# load_task ISSUE_JSON
# Populates T_* globals from an `gh issue view --json` object.
load_task() {
  local obj="$1"
  T_NUMBER=$(jq -r '.number' <<<"$obj")
  T_TITLE=$(jq -r '.title // ""' <<<"$obj")
  T_URL=$(jq -r '.url // ""' <<<"$obj")
  T_STATE_VALUE=$(jq -r '.state // ""' <<<"$obj")
  T_UPDATED=$(jq -r '.updatedAt // ""' <<<"$obj")
  T_LABELS=$(jq -r '.labels[]?.name' <<<"$obj")
  T_ASSIGNEES=$(jq -r '.assignees[]?.login' <<<"$obj")
  T_OPEN_BLOCKERS=$(jq -r '[.blockedBy.nodes[]? | select(.state == "OPEN") | .number] | sort | .[]' <<<"$obj")
  T_ALL_BLOCKERS=$(jq -r '[.blockedBy.nodes[]? | .number] | sort | .[]' <<<"$obj")
  T_EPIC=$(jq -r '.parent.number // empty' <<<"$obj")
  T_COMMENTS_JSON=$(jq -c '.comments // []' <<<"$obj")
  T_REVIEWS_JSON=$(jq -c '.reviews // []' <<<"$obj")
  T_BODY=$(jq -r '.body // ""' <<<"$obj" | sed $'s/\r*$//')
  T_ISSUE_TYPE=$(jq -r '.issueType.name // ""' <<<"$obj")
  T_ISSUE_TYPE=${T_ISSUE_TYPE%$'\r'}

  T_STATES=$(grep '^state:' <<<"$T_LABELS" || true)
  local state_count
  state_count=$(lines_of "$T_STATES" | wc -l | tr -d ' ')
  [[ "$state_count" -gt 1 ]] && T_STATE_CONFLICT=1 || T_STATE_CONFLICT=0
  grep -Fxq needs-human <<<"$T_LABELS" && T_NEEDS_HUMAN=1 || T_NEEDS_HUMAN=0
  grep -Fxq kind:epic <<<"$T_LABELS" && T_IS_EPIC=1 || T_IS_EPIC=0

  T_STATE=$(state_of "$T_LABELS")
  T_CLAIM=$(claim_role "$T_LABELS")
  T_BLOCKED_BY="$T_OPEN_BLOCKERS"
  T_DEPENDS="$T_ALL_BLOCKERS"
  T_AUTONOMY=agent-ok
  [[ "$T_NEEDS_HUMAN" == 1 ]] && T_AUTONOMY=needs-human

  T_GOAL=$(section_key "$T_BODY" goal)
  T_CONTEXT=$(section_key "$T_BODY" context)
  T_SCOPE=$(section_key "$T_BODY" scope)
  T_SCOPE_PATHS=$(parse_scope <<<"$T_SCOPE")
  T_NON_GOALS=$(section_key "$T_BODY" non_goals)
  T_ACCEPTANCE=$(section_key "$T_BODY" acceptance)
  T_VISUAL_PROOF=$(section_key "$T_BODY" visual_proof)
  T_EVIDENCE=$(section_key "$T_BODY" evidence)
  T_COMPACT=0
  compact_issue "$T_BODY" && T_COMPACT=1
  T_LEGACY_PROOF=0
  [[ "$T_COMPACT" == 0 && -z "$T_EVIDENCE" && -n "$T_VISUAL_PROOF" ]] && T_LEGACY_PROOF=1
  T_TASK_TYPE="${T_TITLE%%:*}"
  if [[ "$T_IS_EPIC" == 1 ]]; then
    T_TASK_TYPE=epic
  elif [[ "$T_COMPACT" == 0 && -z "$T_EVIDENCE" && -n "$T_ISSUE_TYPE" ]]; then
    T_TASK_TYPE="${T_ISSUE_TYPE,,}"
  fi
  T_VERIFY=$(verify_lines "$T_BODY")
  T_NOTES=$(section_key "$T_BODY" agent_notes)

  T_PRIORITY=""
  T_SIZE=""
  if [[ "$T_IS_EPIC" == 1 ]]; then
    T_PRIORITY=$(label_value "$T_LABELS" priority: || true)
    [[ -z "$T_PRIORITY" ]] && T_PRIORITY=$(choice_from_sections "$T_BODY" "$(printf '%s\n' "${PRIORITIES[@]}")" P3 "Priority" "Приоритет")
    T_SIZE=$(label_value "$T_LABELS" size: || true)
    [[ -z "$T_SIZE" ]] && T_SIZE=$(choice_from_sections "$T_BODY" "$(printf '%s\n' "${SIZES[@]}")" M "Size" "Размер")
  fi
  T_AREA=$(label_value "$T_LABELS" area: || true)
  [[ -z "$T_AREA" ]] && T_AREA=$(choice_from_sections "$T_BODY" "$AREAS" "?" "Area" "Область")
  T_BRANCH=$(suggest_branch "$T_NUMBER" "$T_TITLE")

  load_verdict "$T_COMMENTS_JSON" "$T_REVIEWS_JSON"
}

# Lines that can carry a role verdict: no fences, no blockquotes, trimmed.
verdict_lines() {
  awk '
    /^[[:space:]]*```/ { fence = !fence; next }
    fence { next }
    {
      line = $0
      sub(/^[[:space:]]+/, "", line)
      sub(/[[:space:]]+$/, "", line)
      if (line == "" || line ~ /^>/) next
      print line
    }' | tr '[:upper:]' '[:lower:]'
}

load_verdict() {
  local obj="$1" reviews="${2:-[]}" body first line
  T_VERDICT_REVIEW=""
  T_VERDICT_FIXES=0
  T_VERDICT_ROUNDS=0
  T_DIRECTION=""
  T_DIRECTION_ROUNDS=0
  # Старые вердикты-комментарии читаем как fallback. Если на PR есть
  # GitHub-review с заголовком вердикта, он главнее и не задваивает раунды.
  while IFS= read -r body_json; do
    body=$(jq -r '.' <<<"$body_json")
    local -a lines=()
    mapfile -t lines < <(verdict_lines <<<"$body")
    first="${lines[0]:-}"
    case "$first" in
      review:claim*) : ;;
      review:*)
        if [[ "$first" == *approve* ]]; then T_VERDICT_REVIEW=approve
        elif [[ "$first" == *change* ]]; then T_VERDICT_REVIEW=changes; fi
        [[ "$first" == *change* ]] && T_VERDICT_ROUNDS=$((T_VERDICT_ROUNDS + 1))
        ;;
      fix:*)
        [[ "$first" == fix:claim* ]] || T_VERDICT_FIXES=$((T_VERDICT_FIXES + 1))
        ;;
    esac
    for line in "${lines[@]:-}"; do
      [[ "$line" == direction:* ]] || continue
      local rest="${line#direction:}"
      rest="${rest#"${rest%%[![:space:]]*}"}"
      case "$rest" in
        ok*) T_DIRECTION=ok ;;
        change*) T_DIRECTION=changes ;;
        draft*) T_DIRECTION=draft; T_DIRECTION_ROUNDS=$((T_DIRECTION_ROUNDS + 1)) ;;
      esac
    done
  done < <(jq -r 'sort_by(.createdAt // "")[] | (.body // "") | @json' <<<"$obj")

  local review="" rounds=0 seen=0
  while IFS= read -r body_json; do
    body=$(jq -r '.' <<<"$body_json")
    local -a review_lines=()
    mapfile -t review_lines < <(verdict_lines <<<"$body")
    first="${review_lines[0]:-}"
    case "$first" in
      \#*)
        if [[ "$first" == *approve* || "$first" == *одобр* ]]; then
          seen=1; review=approve
        elif [[ "$first" == *change* || "$first" == *"нужны изменения"* || "$first" == *"НУЖНЫ ИЗМЕНЕНИЯ"* ]]; then
          seen=1; review=changes; rounds=$((rounds + 1))
        fi
        ;;
      review:*)
        if [[ "$first" == *approve* ]]; then
          seen=1; review=approve
        elif [[ "$first" == *change* ]]; then
          seen=1; review=changes; rounds=$((rounds + 1))
        fi
        ;;
    esac
  done < <(jq -r 'sort_by(.submittedAt // .createdAt // "")[] | (.body // "") | @json' <<<"$reviews")
  if [[ "$seen" == 1 ]]; then
    T_VERDICT_REVIEW="$review"
    T_VERDICT_ROUNDS="$rounds"
  fi
}

render_task() {
  local rank="" tag="$T_AREA"
  [[ -n "$T_PRIORITY" ]] && rank="$T_PRIORITY/"
  [[ -n "$T_SIZE" ]] && tag="${T_SIZE}/${T_AREA}"
  printf '#%s  %s%s  %s\n' "$T_NUMBER" "$rank" "$tag" "$T_TITLE"
  printf '  state: %s  autonomy: %s\n' "$(lines_of "$T_STATES" | paste -sd, - | sed 's/,/, /g')" "${T_AUTONOMY:-}"
  [[ -n "$T_VERIFY" ]] && printf '  verify: %s\n' "$(lines_of "$T_VERIFY" | head -1)"
  [[ -n "$T_DEPENDS" ]] && printf '  depends on: %s\n' "$(lines_of "$T_DEPENDS" | sed 's/^/#/' | paste -sd, - | sed 's/,/, /g')"
  [[ -n "$T_EPIC" ]] && printf '  epic: #%s\n' "$T_EPIC"
  [[ -n "$T_CLAIM" ]] && printf '  claim: %s\n' "$T_CLAIM"
  [[ "$T_NEEDS_HUMAN" == 1 ]] && printf '  waiting: human (needs-human)\n'
  [[ -n "$T_DIRECTION" ]] && printf '  direction: %s (раундов: %s)\n' "$T_DIRECTION" "$T_DIRECTION_ROUNDS"
  [[ "$T_STATE_CONFLICT" == 1 ]] && printf '  warning: несколько state-меток: %s\n' "$(lines_of "$T_STATES" | paste -sd, - | sed 's/,/, /g')"
}

task_json() {
  jq -n \
    --argjson number "$T_NUMBER" \
    --arg title "$T_TITLE" \
    --arg url "$T_URL" \
    --arg state_value "$T_STATE_VALUE" \
    --argjson labels "$(json_lines_array "$T_LABELS")" \
    --argjson states "$(json_lines_array "$T_STATES")" \
    --argjson state_conflict "$( [[ "$T_STATE_CONFLICT" == 1 ]] && echo true || echo false )" \
    --argjson needs_human "$( [[ "$T_NEEDS_HUMAN" == 1 ]] && echo true || echo false )" \
    --argjson is_epic "$( [[ "$T_IS_EPIC" == 1 ]] && echo true || echo false )" \
    --argjson blocked_by "$(json_lines_array "$T_BLOCKED_BY")" \
    --argjson assignees "$(json_lines_array "$T_ASSIGNEES")" \
    --arg priority "$T_PRIORITY" \
    --arg size "$T_SIZE" \
    --arg area "$T_AREA" \
    --arg autonomy "$T_AUTONOMY" \
    --arg state "$T_STATE" \
    --arg goal "$T_GOAL" \
    --arg context "$T_CONTEXT" \
    --arg scope "$T_SCOPE" \
    --argjson scope_paths "$(json_lines_array "$T_SCOPE_PATHS")" \
    --arg non_goals "$T_NON_GOALS" \
    --arg acceptance "$T_ACCEPTANCE" \
    --arg evidence "$T_EVIDENCE" \
    --arg issue_type "$T_TASK_TYPE" \
    --arg visual_proof "$T_VISUAL_PROOF" \
    --argjson verify "$(json_lines_array "$T_VERIFY")" \
    --argjson depends_on "$(json_lines_array "$T_DEPENDS")" \
    --arg epic "$T_EPIC" \
    --arg notes "$T_NOTES" \
    --argjson comments "$T_COMMENTS_JSON" \
    --arg claim "$T_CLAIM" \
    --arg review "$T_VERDICT_REVIEW" \
    --argjson fixes "$T_VERDICT_FIXES" \
    --argjson rounds "$T_VERDICT_ROUNDS" \
    --arg direction "$T_DIRECTION" \
    --argjson direction_rounds "$T_DIRECTION_ROUNDS" \
    --arg suggested_branch "$T_BRANCH" \
    '{
      number: $number, title: $title, url: $url, state_value: $state_value,
      labels: $labels, states: $states, state_conflict: $state_conflict,
      needs_human: $needs_human, is_epic: $is_epic, blocked_by: $blocked_by,
      assignees: $assignees,
      priority: (if $priority == "" then null else $priority end),
      size: (if $size == "" then null else $size end), area: $area, autonomy: $autonomy, state: $state,
      goal: $goal, context: $context, scope: $scope, scope_paths: $scope_paths,
      non_goals: $non_goals, acceptance: $acceptance, evidence: $evidence, issue_type: $issue_type, visual_proof: $visual_proof,
      verify: $verify, depends_on: $depends_on,
      epic: (if $epic == "" then null else ($epic | tonumber) end),
      notes: $notes, comments: $comments, claim: (if $claim == "" then null else $claim end),
      verdict: { review: (if $review == "" then null else $review end), fixes: $fixes, rounds: $rounds },
      direction: (if $direction == "" then null else $direction end),
      direction_rounds: $direction_rounds,
      suggested_branch: $suggested_branch
    }'
}
