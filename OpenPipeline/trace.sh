#!/usr/bin/env bash
# Sourced by pipeline. Keep untrusted arguments, bodies, account names and output out of storage.
TRACE_ON=
OPT_OVERRIDE=
TRACE_PUBLISH=
TRACE_ID=
TRACE_ROLE=unknown
TRACE_STAGE=none
TRACE_SHA=
TRACE_COUNT=
TRACE_DIR=

trace_settings() {
  local settings
  settings=$(jq -er '[.monitoring.trace == true, .monitoring.publish == true,
    .monitoring.optimizer == true, (.monitoring.batch | if type=="number" and .>=1 then floor else 50 end)] | @tsv' <<<"$CONFIG_JSON") || return 1
  local record publish
  read -r record publish OPT_ENABLED OPT_BATCH <<<"$settings"
  OPT_ENABLED=${OPT_OVERRIDE:-${OPENPIPELINE_OPTIMIZER:-$OPT_ENABLED}}
  TRACE_ON=${TRACE_ON:-${OPENPIPELINE_TRACE:-$record}}
  TRACE_PUBLISH=${TRACE_PUBLISH:-${OPENPIPELINE_PUBLISH:-$publish}}
}

trace_dir() {
  local common scope key
  common=$(git -C "$PIPELINE_ROOT" rev-parse --git-common-dir 2>/dev/null) || return 1
  case "$common" in /*|?:/*) ;; *) common="$PIPELINE_ROOT/$common" ;; esac
  scope=${REPO:-${GH_REPO:-}}
  if [[ -z "$scope" ]]; then
    scope=$(git -C "$PIPELINE_ROOT" remote get-url origin 2>/dev/null || true)
    scope=${scope##*@}
    scope=${scope#https://}
    scope=${scope%.git}
    scope=${scope#github.com:}
    scope=${scope#github.com/}
  fi
  key=$(printf '%s' "${scope,,}" | git hash-object --stdin) || return 1
  TRACE_DIR="$common/openpipeline/$key"
}

trace_begin() {
  [[ -z "$TRACE_ID" && "$1" =~ ^[1-9][0-9]{0,9}$ ]] || return 0
  trace_settings && [[ "$TRACE_ON" == true ]] || return 0
  trace_dir && mkdir -p "$TRACE_DIR" || { warn "trace: журнал Git недоступен"; return 0; }
  if [[ "$command_name" == verify ]]; then TRACE_SHA=$(git rev-parse --verify HEAD 2>/dev/null) || TRACE_SHA=-; fi
  TRACE_ID=$1
  TRACE_COMMAND=${command_name//_/-}
  TRACE_START=$(date +%s)
  TRACE_COUNT=$(mktemp "$TRACE_DIR/calls.XXXXXXXX") || TRACE_COUNT=
  # Count CLI invocations including subshells. Never store their arguments.
  gh() {
    if [[ -n "$TRACE_COUNT" ]]; then printf . >>"$TRACE_COUNT"; fi
    command gh "$@"
  }
  trap 'trace_finish "$?"' EXIT
}

trace_finish() {
  local rc=$1 calls=0 sha=- elapsed
  if [[ -n "$TRACE_COUNT" ]]; then
    calls=$(wc -c <"$TRACE_COUNT")
    rm -f "$TRACE_COUNT"
    TRACE_COUNT=
  fi
  case "$TRACE_ROLE" in author|reviewer|planner|fixer|finalizer|escalator|merge) ;; *) TRACE_ROLE=unknown ;; esac
  case "$TRACE_STAGE" in ready|review|fix|approved|epic-final|rework|escalated) ;; *) TRACE_STAGE=none ;; esac
  if [[ "$TRACE_COMMAND" == verify ]]; then sha=${TRACE_SHA:--}; fi
  elapsed=$(( $(date +%s) - TRACE_START ))
  printf '%s %s %s %s %s %s %s %s %s\n' "$TRACE_ID" "$TRACE_START" "$elapsed" "$TRACE_COMMAND" "$TRACE_ROLE" "$TRACE_STAGE" "$rc" "$((calls))" "$sha" >>"$TRACE_DIR/$TRACE_ID.log" || return 0
  [[ "$rc" == 0 && "$TRACE_PUBLISH" == true ]] || return 0
  case "$TRACE_COMMAND" in
    stage|review|release|human|pr-human|fail|block|done|merge)
      trace_publish "$TRACE_ID" 2>/dev/null || warn "trace #$TRACE_ID: отчёт остался локально. Повторить: pipeline trace $TRACE_ID --publish" ;;
  esac
  return 0
}

trace_report() {
  local mode=$1
  shift
  jq -Rn --arg mode "$mode" -f "$SCRIPT_DIR/trace.jq" "$@"
}

trace_api() {
  if command -v timeout >/dev/null 2>&1 && timeout --version 2>/dev/null | grep -q GNU; then
    timeout 12s gh api "$@"
  else
    command gh api "$@"
  fi
}

trace_publish() (
  local id=$1 repo marker body login rows comment lock
  repo=${REPO:-${GH_REPO:-}}
  if [[ -z "$repo" ]]; then repo='{owner}/{repo}'
  elif [[ ! "$repo" =~ ^[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+$ ]]; then return 1
  fi
  marker='<!-- openpipeline:trace:v1 -->'
  lock="$TRACE_DIR/$id.lock"
  mkdir "$lock" 2>/dev/null || return 1
  trap 'rmdir "$lock"' EXIT
  body=$(trace_report markdown "$TRACE_DIR/$id.log" | jq -er .) || return 1
  body="$marker"$'\n'"$body"
  login=$(trace_api user --jq .login) || return 1
  [[ -n "$login" && "$login" != null ]] || return 1
  rows=$(trace_api "repos/$repo/issues/$id/comments?per_page=100" --paginate) || return 1
  comment=$(jq -sr --arg login "$login" --arg marker "$marker" --arg body "$body" '
    [ .[][] | select(.user.login==$login and ((.body // "")|startswith($marker))) ][0]
    | if . == null then "new" elif .body==$body then "same" else .id end' <<<"$rows") || return 1
  case "$comment" in
    same) return 0 ;;
    new) trace_api "repos/$repo/issues/$id/comments" -f "body=$body" >/dev/null ;;
    *) [[ "$comment" =~ ^[1-9][0-9]*$ ]] && trace_api -X PATCH "repos/$repo/issues/comments/$comment" -f "body=$body" >/dev/null ;;
  esac
)

cmd_trace() {
  local id=${1:-} mode=${2:---json}
  [[ "$id" =~ ^[1-9][0-9]{0,9}$ ]] || die "trace: нужен номер issue или PR"
  trace_settings && trace_dir && [[ -s "$TRACE_DIR/$id.log" ]] || die "trace: нет событий #$id"
  case "$mode" in
    --json) trace_report json "$TRACE_DIR/$id.log" ;;
    --markdown) trace_report markdown "$TRACE_DIR/$id.log" | jq -er . ;;
    --publish) [[ "$TRACE_PUBLISH" == true && "$TRACE_ON" == true ]] || die "trace: публикация отключена"
      trace_publish "$id" ;;
    *) die "trace: неизвестный режим" ;;
  esac
}

cmd_optimize() {
  local mode=${1:---json} total previous=0 report
  trace_settings && trace_dir || return 1
  if [[ "$mode" == --check ]]; then
    [[ "$OPT_ENABLED" == true && "$TRACE_ON" == true ]] || return 1
  fi
  if [[ "$mode" == --last ]]; then
    [[ -s "$TRACE_DIR/latest.md" ]] || die "optimize: пока нет отчётов"
    cat "$TRACE_DIR/latest.md"
    return
  fi
  local -a logs=("$TRACE_DIR"/[0-9]*.log)
  [[ -f "${logs[0]:-}" ]] || logs=(/dev/null)
  report=$(trace_report aggregate "${logs[@]}") || return 1
  total=$(jq -r .completed <<<"$report")
  if [[ -f "$TRACE_DIR/analyzed" ]]; then read -r previous <"$TRACE_DIR/analyzed"; fi
  [[ "$previous" =~ ^[0-9]+$ ]] || previous=0
  case "$mode" in
    --check) ((total - previous >= OPT_BATCH)) ;;
    --json) jq --argjson previous "$previous" '. + {new_completed:(.completed-$previous)}' <<<"$report" ;;
    --ack)
      [[ "$2" =~ ^[1-9][0-9]*$ && "$2" -gt "$previous" && "$2" -le "$total" ]] || die "optimize: неверный счётчик"
      [[ "$3" == --finding && "$4" =~ ^(repeat_verify|repeat_reads|missing_claim|fixes|handoff|insufficient)$ ]] || die "optimize: нужен --finding CODE"
      [[ ! -t 0 ]] || die "optimize: передай отчёт через stdin"
      local summary tmp
      summary=$(head -c 16384) || return 1
      [[ -n "$summary" ]] || die "optimize: пустой отчёт"
      tmp=$(mktemp "$TRACE_DIR/optimizer.XXXXXXXX") || return 1
      printf '# Optimizer · %s · %s\n\n%s\n' "$2" "$4" "$summary" >"$tmp" && mv "$tmp" "$TRACE_DIR/latest.md" || return 1
      printf '%s\n' "$2" >"$TRACE_DIR/analyzed" ;;
    *) die "optimize: неизвестный режим" ;;
  esac
}
