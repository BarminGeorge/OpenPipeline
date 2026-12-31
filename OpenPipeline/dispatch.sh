# Local dispatch entry points. GitHub claims show assignment; SQLite owns the run.

dispatch_python() {
  local executable
  for executable in python3 python py; do
    command -v "$executable" >/dev/null 2>&1 || continue
    local -a runner=("$executable")
    [[ "$executable" == py ]] && runner+=(-3)
    if "${runner[@]}" -c 'import sqlite3, sys; sys.exit(sys.version_info < (3, 8))' 2>/dev/null; then
      (( $# > 0 )) || return 0
      "${runner[@]}" "$SCRIPT_DIR/dispatch.py" "$@"
      return
    fi
  done
  warn "dispatch: нужен Python 3.8+ с sqlite3."
  return 1
}

dispatch_owns_claim() {
  [[ "${OPENPIPELINE_DISPATCH_OWNER:-}" == "$1:$2" &&
     ( -z "$REPO" || "${REPO,,}" == "${OPENPIPELINE_DISPATCH_REPO:-}" ) ]]
}

cmd_dispatch() (
  local number="" expected="" closed=0 list=0 recover="" slug
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --state) expected="${2:?dispatch: нужен state}"; shift 2 ;;
      --repo) REPO="${2:?dispatch: нужен owner/repo}"; REPO_ARGS=(--repo "$REPO"); shift 2 ;;
      --closed) closed=1; shift ;;
      --list) list=1; shift ;;
      --recover) recover="${2:?dispatch: нужен token}"; shift 2 ;;
      [1-9]*) [[ -z "$number" && "$1" =~ ^[1-9][0-9]*$ ]] || die "dispatch: нужен один номер issue"; number="$1"; shift ;;
      *) die "dispatch: неизвестный аргумент $1" ;;
    esac
  done

  cd "$PIPELINE_ROOT" || return 1
  slug=$(repo_slug) || die "dispatch: не удалось определить репозиторий"
  [[ "$slug" =~ ^[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+$ ]] || die "dispatch: нужен owner/repo"
  REPO="$slug"; REPO_ARGS=(--repo "$slug")
  if [[ "$list" == 1 ]]; then
    [[ -z "$number$expected$recover" && "$closed" == 0 ]] || die "dispatch: --list принимает только --repo"
    dispatch_python "$slug" list
    return
  fi
  [[ -n "$number" ]] || die "dispatch: нужен номер issue"
  if [[ -n "$recover" ]]; then
    [[ -z "$expected" && "$closed" == 0 ]] || die "dispatch: --recover несовместим с запуском"
    dispatch_python "$slug" recover "$number" "$recover"
    return
  fi
  if [[ "$closed" == 1 ]]; then
    [[ -z "$expected" ]] || die "dispatch: --closed несовместим с --state"
    local obj
    obj=$(gh_issue_view "$number" "$ISSUE_FIELDS_STATE") || die "dispatch: не удалось прочитать #$number"
    load_task "$obj"
    [[ "$T_STATE_VALUE" == CLOSED && "$T_TITLE" != "chore: проверка цепочки Orca"* ]] || return 0
    cmd_epic_watch --issue "$number" || warn "dispatch: epic-watch #$number не сработал"
    cmd_sweep --apply
    return
  fi
  [[ -z "$expected" || "$SWEEP_STATES" == *" $expected "* ]] || die "dispatch: неизвестный этап $expected"
  dispatch_python "$slug" run "$number" bash "$SCRIPT_DIR/pipeline" --repo "$slug" _dispatch-worker "$number" "$expected"
)

dispatch_worker() {
  local number="$1" expected="$2" marker="${OPENPIPELINE_DISPATCH_MARKER:-}"
  [[ -n "$marker" ]] || die "dispatch: запуск роли требует захвата"
  unset OPENPIPELINE_DISPATCH_OWNER OPENPIPELINE_DISPATCH_REPO

  local obj role worker state spec harness model prompt adapter
  obj=$(gh_issue_view "$number" "$ISSUE_FIELDS_STATE") || die "dispatch: не удалось прочитать #$number"
  load_task "$obj"
  state="$T_STATE"
  role=$(role_for_state "$state")
  if [[ "$T_STATE_VALUE" != OPEN || "$T_NEEDS_HUMAN" == 1 || -n "$T_CLAIM" ||
        "$T_STATE_CONFLICT" == 1 || -z "$role" || ( -n "$expected" && "$state" != "$expected" ) ]]; then
    printf 'dispatch: #%s больше не готова к запуску (%s)\n' "$number" "$state"
    return 75
  fi
  if [[ "$role" == merge ]]; then
    cmd_merge --issue "$number"
    return
  fi
  if [[ "$role" == finalizer || "$role" == planner ]]; then
    [[ "$T_IS_EPIC" == 1 ]] || return 75
  else
    [[ "$T_IS_EPIC" == 0 && -z "$T_BLOCKED_BY" ]] || return 75
  fi
  if [[ "$role" == author && "$T_TITLE" == "chore: проверка цепочки Orca"* ]]; then
    cmd_claim "$number" --role author
    return
  fi

  worker="$role"
  if [[ "$role" == author && ( "$T_TASK_TYPE" == docs || "$T_TITLE" == docs:* ) ]]; then
    worker=author-docs
  fi
  spec=$(role_model_spec "$worker")
  harness="${spec%%/*}"; model="${spec#*/}"
  local -a launch
  case "$harness" in
    codex)
      launch=(codex exec --sandbox workspace-write -c approval_policy=never
              -c sandbox_workspace_write.network_access=true --color never)
      [[ -z "$model" ]] || launch+=(--model "$model") ;;
    opencode)
      adapter="$PIPELINE_ROOT/OpenPipeline/harness/runtime/opencode.jsonc"
      if [[ ! -f "$adapter" ]]; then adapter="$PIPELINE_ROOT/opencode.jsonc"; fi
      [[ -f "$adapter" ]] || die "dispatch: настрой адаптер OpenCode для проекта"
      launch=(env "OPENCODE_CONFIG=$adapter" opencode run --standalone --agent "$worker")
      [[ -z "$model" ]] || launch+=(--model "$model") ;;
    *) die "dispatch: неизвестный адаптер $harness" ;;
  esac
  command -v "$harness" >/dev/null 2>&1 || die "dispatch: не найден CLI $harness"
  case "$role" in
    author|reviewer|fixer)
      OPENPIPELINE_DISPATCH_EXPECTED="$state" cmd_claim "$number" --role "$role" --agent "$worker" || return
      export OPENPIPELINE_DISPATCH_OWNER="$number:$role" OPENPIPELINE_DISPATCH_REPO="${REPO,,}" ;;
  esac
  printf -v prompt 'Issue #%s. Выполни bash OpenPipeline/pipeline brief %s --role %s. Прочитай указанные файлы и выполни один переход в этой сессии.' \
    "$number" "$number" "$role"
  if dispatch_owns_claim "$number" "$role"; then
    prompt+=" Захват уже выставлен диспетчером."
  fi
  : >"$marker" || die "dispatch: не удалось записать запуск агента"
  printf 'dispatch: #%s → %s (%s)\n' "$number" "$worker" "$harness"
  "${launch[@]}" "$prompt" </dev/null
  local result=$?
  # For a signal or ambiguous termination, leave the reservation for recovery.
  (( result < 128 )) || return "$result"
  rm -- "$marker" || return 1

  obj=$(gh_issue_view "$number" "$ISSUE_FIELDS_STATE") || die "dispatch: не удалось проверить итог #$number"
  load_task "$obj"
  if [[ "$T_STATE_VALUE" == OPEN && "$T_STATE" == "$state" && "$T_NEEDS_HUMAN" == 0 ]] &&
     { (( result != 0 )) || [[ "$T_CLAIM" == "$role" ]]; }; then
    cmd_fail "$number" --note "Сессия $worker завершилась без перехода (код $result)." || return 1
  fi
  return "$result"
}
