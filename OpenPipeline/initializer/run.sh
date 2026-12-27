#!/usr/bin/env bash
# Short-lived CLI calls must not start a persistent OpenCode service.
initializer_opencode() {
  local limit=$1 action=$2 help
  shift 2
  help=$(timeout 5 opencode "$action" --help </dev/null 2>&1) || return 1
  if [[ "$help" == *--standalone* ]]; then
    set -- --standalone "$@"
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
      OPENCODE_CONFIG_CONTENT='{"permission":{"*":"deny"}}' initializer_opencode 120 run --model "$model" --format json <prompt |
        jq -r 'select(.type=="text")|.part.text' >reply ;;
    claude)
      timeout 120 claude --print --model "$model" --tools "" --no-session-persistence --setting-sources user <prompt >reply ;;
    antigravity)
      timeout 120 agy --print --model "$model" --sandbox --mode plan --print-timeout 90 <prompt >reply ;;
    *) exit 1 ;;
  esac
)

cmd_initialize() (
  if [[ "$1" == --catalog ]]; then initializer_catalog live; exit; fi
  [[ $# == 4 && "$1" == --harness && "$3" == --model ]] || die 'initialize --harness NAME --model ID'
  local h=$2 model=$4 dir report check selection plan
  command -v timeout >/dev/null || die 'Для ограничения времени нужен GNU timeout.'
  initializer_catalog live "$h" | jq -e --arg h "$h" --arg m "$model" '(.[$h]//[])|index($m)!=null' >/dev/null ||
    die 'Модель недоступна. Обнови список через openpipeline panel.'
  dir=$(mktemp -d) || exit 1
  trap 'rm -rf "$dir"' EXIT
  report=$(setup_report) || exit 1
  printf 'Проверяю проект и инструкции OpenPipeline…\n'
  for check in check-docs check-skills check-rules; do
    "cmd_${check//-/_}" >/dev/null || die "Исправь ошибки $check и повтори запуск."
  done
  cmd_rules --check >/dev/null || die 'Проверь таблицу переходов.'
  cmd_lessons --check >/dev/null || die 'Проверь журнал уроков.'
  selection=$(jq -cn --arg h "$h" --arg model "$model" '{harness:$h,model:$model}') || exit 1
  {
    cat "$SCRIPT_DIR/initializer/plan.md" || exit 1
    jq --arg h "$h" '{status,adapters,harness:$h}' <<<"$report"
  } >"$dir/prompt" || exit 1
  printf 'Проверяю доступ к %s · %s…\n' "$h" "$model"
  initializer_ask "$dir" "$h" "$model" 2>/dev/null || die 'Модель не ответила. Проверь вход в CLI и доступ к модели.'
  plan=$(jq -es 'if length==1 then .[0] | select(.action=="initialize" and (.next|IN("login","origin","access","labels","protection","ready"))) else empty end' "$dir/reply" 2>/dev/null) ||
    die 'Инициализатор не подтвердил план. Настройки не изменены.'
  jq -e '.status.git=="ok" and .status.config!="missing"' <<<"$report" >/dev/null || die 'Проверь Git и pipeline.config.json.'
  local initializer_result=""
  cmd_setup --detect --no-orca --harness "$h" || exit 1
  report=$initializer_result
  jq -e --arg h "$h" '.status.git=="ok" and .status.config!="missing" and (.adapters|ascii_downcase|split(" ")|index($h)!=null)' <<<"$report" >/dev/null ||
    die 'Не удалось подтвердить адаптер и настройки.'
  setup_config set models.initializer "$selection" || exit 1
  setup_render "$SCRIPT_DIR/setup.html" 0 "$report" || exit 1
  setup_print '.next|{login:"Проверь gh auth login.",origin:"Подключи origin для работы с GitHub.",access:"Проверь gh repo view.",labels:"Проверь метки GitHub.",protection:"Проверь защиту ветки.",ready:"Базовая настройка завершена."}[.]' <<<"$plan"
)

cmd_panel() {
  command -v node >/dev/null || die 'Для запуска из браузера нужен Node.js 18+. Без него открой OpenPipeline/setup.html.'
  local shell=$BASH
  if command -v cygpath >/dev/null; then shell=$(cygpath -w "$shell"); fi
  node "$SCRIPT_DIR/initializer/panel.mjs" "$shell" "$@"
}
