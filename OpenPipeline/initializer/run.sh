#!/usr/bin/env bash
source "$SCRIPT_DIR/initializer/session.sh"
source "$SCRIPT_DIR/initializer/wizard.sh"

# Short-lived CLI calls must not start a persistent OpenCode service.
initializer_opencode() {
  local limit=$1 action=$2 help
  shift 2
  help=$(timeout 5 opencode "$action" --help </dev/null 2>&1) || return 1
  if [[ "$help" == *--standalone* ]]; then
    set -- --standalone "$@"
    if [[ "$action" == run ]]; then
      local OPENCODE_CONFIG_CONTENT='{"permissions":[{"action":"*","resource":"*","effect":"deny"}]}'
      export OPENCODE_CONFIG_CONTENT
    fi
  elif [[ "$help" == *"background service"* ]]; then
    return 1
  fi
  timeout "$limit" opencode "$action" "$@"
}

# The offline snapshot uses only the local cache and configured identifiers.
initializer_models() (
  local h=$1 mode=$2
  if [[ "$mode" == live ]]; then
    cd "$3" || exit 1
    case "$h" in
      codex) timeout 15 codex debug models | jq -r '.models[]|select(.visibility=="list")|.slug' ;;
      opencode) initializer_opencode 15 models ;;
      antigravity) timeout 15 agy models | cut -f1 ;;
      claude) printf '%s\n' sonnet opus haiku ;;
    esac
  else
    case "$h" in
      codex) jq -r '.models[]|select(.visibility=="list")|.slug' "${CODEX_HOME:-$HOME/.codex}/models_cache.json" ;;
      claude) printf '%s\n' sonnet opus haiku ;;
    esac
    jq -r --arg h "$h" '.models[]?|objects|select(.harness==$h)|.model|strings' <<<"$CONFIG_JSON"
  fi
)

initializer_catalog() (
  local mode=${1:-offline} h exe dir
  dir=$(mktemp -d) || exit 1
  trap 'rm -rf "$dir"' EXIT
  for h in codex opencode claude antigravity; do
    [[ -z "$2" || "$2" == "$h" ]] || continue
    exe=$h
    [[ "$h" != antigravity ]] || exe=agy
    command -v "$exe" >/dev/null || continue
    initializer_models "$h" "$mode" "$dir" >"$dir/$h" 2>/dev/null &
  done
  wait
  for h in codex opencode claude antigravity; do
    [[ -f "$dir/$h" ]] || continue
    jq -Rn --arg h "$h" '{($h):[inputs|rtrimstr("\r")|
      select(test("^[a-zA-Z0-9][a-zA-Z0-9._:/+-]{0,119}$"))|
      select(test("://|github_pat_|gh[pousr]_|(^|/)sk-";"i")|not)|
      select($h!="opencode" or contains("/"))]|unique}' <"$dir/$h"
  done | jq -cs 'add//{}'
)

initializer_ask() (
  local dir=$1 h=$2 model=$3
  cd "$dir" || exit 1
  case "$h" in
    codex)
      timeout 120 codex exec --model "$model" --sandbox read-only --skip-git-repo-check --ephemeral \
        --ignore-user-config --ignore-rules --output-last-message reply - <prompt >/dev/null ;;
    opencode)
      if ! OPENCODE_CONFIG_CONTENT='{"permission":{"*":"deny"}}' initializer_opencode 120 run \
        --model "$model" --format json "$(cat prompt)" >events; then
        if jq -es 'any(.[]; .type=="error" and .error.type=="provider.auth" and
          ((.error.message // "") | contains("OpenCode Go subscription has ended")))' events >/dev/null 2>&1; then
          exit 3
        fi
        exit 1
      fi
      jq -er 'select(.type=="text")|.part.text | strings' events >reply ;;
    claude)
      timeout 120 claude --print --model "$model" --tools "" --no-session-persistence --setting-sources user <prompt >reply ;;
    antigravity)
      timeout 120 agy --print --model "$model" --sandbox --mode plan --print-timeout 90 <prompt >reply ;;
    *) exit 1 ;;
  esac
)

initializer_select_model() {
  command -v timeout >/dev/null || die 'Для ограничения времени нужен GNU timeout.'
  initializer_catalog live "$1" | jq -e --arg h "$1" --arg m "$2" '(.[$h]//[])|index($m)!=null' >/dev/null ||
    die 'Модель недоступна. Проверь список через p initialize --catalog.'
}

initializer_check_instructions() {
  local check
  printf 'Проверяю проект и инструкции OpenPipeline…\n'
  for check in check-docs check-skills check-rules; do
    "cmd_${check//-/_}" >/dev/null || die "Исправь ошибки $check и повтори запуск."
  done
  cmd_rules --check >/dev/null || die 'Проверь таблицу переходов.'
  cmd_lessons --check >/dev/null || die 'Проверь журнал уроков.'
}

initializer_local() {
  local h=$1 model=$2 checks=${3:-} initializer_result="" selection
  local -a args=(--detect --no-orca --harness "$h")
  [[ -z "$checks" ]] || args+=(--checks "$checks")
  if [[ "$(git rev-parse --is-inside-work-tree 2>/dev/null)" != true ]]; then
    git init --initial-branch="$DEFAULT_BRANCH" --quiet || die 'Не удалось создать локальный Git-репозиторий.'
  fi
  cmd_setup "${args[@]}" || return 1
  jq -e --arg h "$h" '.status.git=="ok" and .status.config!="missing" and (.adapters|ascii_downcase|split(" ")|index($h)!=null)' \
    <<<"$initializer_result" >/dev/null || die 'Не удалось подтвердить адаптер и настройки.'
  selection=$(jq -cn --arg h "$h" --arg model "$model" '
    if $h=="codex" and $model=="" then {harness:$h,surface:"desktop"} else {harness:$h,model:$model} end
  ') || return 1
  setup_config set models.initializer "$selection"
}

cmd_initialize() (
  case "$1" in
    --catalog) initializer_catalog live; exit $? ;;
    --prepare) shift; initializer_prepare "$@"; exit $? ;;
    --configure) initializer_wizard; exit $? ;;
    --pending) [[ -f "$INIT_STATE" ]] && initializer_state_read | jq -e '.next<5' >/dev/null; exit $? ;;
    --resume) initializer_resume; exit $? ;;
    --step) [[ $# == 2 && -n "$2" ]] || die 'initialize --step local|github|verify|commit|push'; initializer_next "$2"; exit $? ;;
    --next) initializer_next; exit $? ;;
  esac
  [[ ( $# == 4 || ( $# == 5 && "$5" == --github-project ) ) && "$1" == --harness && "$3" == --model ]] ||
    die 'initialize --harness NAME --model ID [--github-project] или initialize --resume'
  local h=$2 model=$4 dir report github=false
  [[ "$5" != --github-project ]] || github=true
  cd "$PIPELINE_ROOT" || exit 1
  initializer_select_model "$h" "$model" || exit 1
  dir=$(mktemp -d) || exit 1
  trap 'rm -rf "$dir"' EXIT
  report=$(setup_report) || exit 1
  jq -e '.status.git!="missing" and .status.config!="missing"' <<<"$report" >/dev/null ||
    die 'Проверь Git и pipeline.config.json.'
  initializer_check_instructions || exit 1
  {
    cat "$SCRIPT_DIR/initializer/plan.md" || exit 1
    jq --arg h "$h" --argjson github "$github" '{status,adapters,harness:$h,githubProject:$github}' <<<"$report"
  } >"$dir/prompt" || exit 1
  printf 'Проверяю доступ к %s · %s…\n' "$h" "$model"
  local model_status=0
  initializer_ask "$dir" "$h" "$model" 2>/dev/null || model_status=$?
  if [[ "$h" == opencode && "$model_status" == 3 ]]; then
    die 'Подписка OpenCode Go закончилась. Выбери модель другого провайдера или другой harness.'
  fi
  ((model_status == 0)) || die 'Модель не ответила. Проверь вход в CLI и доступ к модели.'
  jq -es 'length==1 and (.[0] | type=="object" and .action=="initialize")' "$dir/reply" >/dev/null 2>&1 ||
    die 'Инициализатор не подтвердил план. Настройки не изменены.'
  initializer_local "$h" "$model" || exit 1
  if [[ "$github" == true ]]; then
    source "$SCRIPT_DIR/initializer/github.sh" || exit 1
    initializer_github "$dir" || exit 1
    report=$(setup_report) || exit 1
    jq -e '.status.remote=="ok" and .status.project=="ok"' <<<"$report" >/dev/null ||
      die 'Не удалось подтвердить доступ к GitHub Project.'
  else report=$(SETUP_SKIP_ORCA=1 setup_report) || exit 1; fi
  setup_render "$SCRIPT_DIR/setup.html" 0 "$report" || exit 1
  if [[ "$github" == true ]]; then
    printf 'Локальная настройка завершена. GitHub Project настроен и проверен.\n'
  else
    printf 'Локальная настройка завершена. Git, адаптер и модель проверены.\n'
  fi
)

cmd_panel() {
  initializer_wizard
}
