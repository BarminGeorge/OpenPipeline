#!/usr/bin/env bash
# Sourced by the CLI. Keep the report independent of the editable HTML.
setup_valid() {
  jq -e 'type=="object" and
    ([.project,.human,.default_branch,.temp_slug] | all(type=="string" and length>0)) and
    (.checks.mode|IN("github","self-hosted","local")) and
    (.checks.runner_labels|type=="array" and all(type=="string" and length>0)) and
    (.checks.mode!="self-hosted" or (.checks.runner_labels|length)>0) and
    (.max_writers|type=="number" and .>=0 and .==floor) and
    (.require_checks|type=="boolean")' >/dev/null 2>&1
}

setup_config() {
  local key=$2 value=$3 tmp candidate old
  [[ "$key" =~ ^[a-zA-Z_][a-zA-Z0-9_-]*(\.[a-zA-Z_][a-zA-Z0-9_-]*)*$ ]] || die "config: нужен ключ, например checks.mode"
  old=$(jq -r --arg k "$key" 'getpath($k|split("."))|type' <<<"$CONFIG_JSON") || return 1
  if [[ "$1" == get ]]; then
    [[ "$old" != null ]] || die "config: неизвестный ключ"
    jq -r --arg k "$key" 'getpath($k|split("."))' <<<"$CONFIG_JSON"
    return
  fi
  [[ $# == 3 && -f "$CONFIG_FILE" && ! -L "$CONFIG_FILE" ]] || die "config set KEY VALUE: нужен файл проекта и значение"
  if [[ "$old" == string && "$value" != \"* ]]; then
    value=$(jq -Rn --arg v "$value" '$v')
  fi
  value=$(jq -cs 'if length==1 then .[0] else error("expected one value") end' <<<"$value" 2>/dev/null) ||
    die "config: неверный JSON"
  candidate=$(jq --arg k "$key" --argjson v "$value" --arg old "$old" '
    if $old!="null" and ($v|type)!=$old then error("wrong type") else setpath($k|split(".");$v) end
    ' "$CONFIG_FILE" 2>/dev/null) || die "config: неверный тип значения"
  jq -s '.[0]*.[1]' <<<"$DEFAULT_CONFIG $candidate" | setup_valid || die "config: проверь настройки и режим проверок"
  tmp=$(mktemp "$CONFIG_FILE.XXXXXX") || return 1
  printf '%s\n' "$candidate" >"$tmp" && mv "$tmp" "$CONFIG_FILE" || return 1
  CONFIG_JSON=$(config_json)
}

setup_report() (
  cd "$PIPELINE_ROOT" || exit 1
  local git_state=missing gh_state=missing labels=unknown protection=unknown project=optional orca=optional lean=optional
  local config=ok adapters=() slug names branch info
  [[ -f "$CONFIG_FILE" ]] && setup_valid <<<"$CONFIG_JSON" && jq -e 'type=="object"' "$CONFIG_FILE" >/dev/null 2>&1 || config=missing
  if [[ "$config" == ok ]] && jq -e '.human=="your-github-login" or .project=="Your project"' <<<"$CONFIG_JSON" >/dev/null; then config=attention; fi
  if command -v git >/dev/null; then
    git_state=attention
    [[ "$(git rev-parse --is-inside-work-tree 2>/dev/null)" == true ]] && git_state=ok
  fi
  [[ -f opencode.jsonc ]] && adapters+=(OpenCode)
  [[ -f .codex/author.config.toml ]] && adapters+=(Codex)
  [[ -f .claude/agents/author.md ]] && adapters+=(Claude)
  [[ -f .agents/agents/author.md ]] && adapters+=(Antigravity)
  if [[ -f .github/project.json ]]; then
    project=attention
    jq -e '.id and .number and .owner and .fields.Status' .github/project.json >/dev/null 2>&1 && project=ok
  fi
  if [[ -f lean-toolchain || -f lakefile.lean || -f lakefile.toml ]]; then
    lean=attention
    command -v lake >/dev/null && lean=ok
  fi
  if orca_cli >/dev/null 2>&1; then
    orca=unknown
    if [[ "${SETUP_ORCA_STATUS:-}" == ok ]]; then orca=ok
    elif [[ "${SETUP_ORCA_STATUS:-}" == attention ]]; then orca=attention
    elif [[ "${SETUP_SKIP_ORCA:-0}" != 1 ]]; then
      cmd_orca_check --bot "${SETUP_BOT:-pipeline}" >/dev/null 2>&1 && orca=ok || orca=attention
    fi
  fi
  if command -v gh >/dev/null; then
    gh_state=unknown
    if gh auth status >/dev/null 2>&1 && slug=$(api_repo) && [[ "$slug" =~ ^[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+$ ]]; then
      gh_state=ok
      if [[ "$project" == ok ]]; then
        local owner number
        owner=$(jq -r '.owner' .github/project.json)
        number=$(jq -r '.number' .github/project.json)
        if [[ "$owner" =~ ^[a-zA-Z0-9_-]+$ && "$number" =~ ^[1-9][0-9]*$ ]]; then
          gh project view "$number" --owner "$owner" --format json >/dev/null 2>&1 || project=unknown
        else project=attention; fi
      fi
      if names=$(gh label list --limit 1000 --json name "${REPO_ARGS[@]}" 2>/dev/null); then
        labels=attention
        jq -e --argjson have "$names" '([.[].name]-[$have[].name])|length==0' .github/labels.json >/dev/null 2>&1 && labels=ok
      fi
      branch=$(jq -nr --arg b "$DEFAULT_BRANCH" '$b|@uri')
      if info=$(gh api "repos/$slug/branches/$branch" 2>/dev/null); then
        protection=attention
        jq -e '.protected==true' <<<"$info" >/dev/null 2>&1 && protection=ok
      fi
    elif [[ "$project" == ok ]]; then project=unknown; fi
  elif [[ "$project" == ok ]]; then project=unknown
  fi
  jq -n --arg git "$git_state" --arg gh "$gh_state" --arg config "$config" --arg labels "$labels" \
    --arg protection "$protection" --arg project "$project" --arg orca "$orca" --arg lean "$lean" --arg adapters "${adapters[*]}" '
    {adapters:$adapters,status:{git:$git,jq:"ok",gh:$gh,config:$config,
      harness:(if $adapters=="" then "attention" else "ok" end),
      labels:$labels,protection:$protection,project:$project,orca:$orca,lean:$lean}}
    | .ok=([.status[]]|all(.!="missing" and .!="attention"))'
)

setup_render() {
  local out=$1 force=$2 report=$3 target="$SCRIPT_DIR/setup.html" manifest="$SCRIPT_DIR/.managed" prev="" tmp data hash
  [[ ! -L "$out" && ! -L "$manifest" && ! -d "$out" ]] || die "setup: недопустимый путь"
  if [[ -e "$out" && "$out" -ef "$target" ]]; then out=$target; fi
  if [[ -f "$manifest" && "$out" == "$target" ]]; then
    prev=$(awk '$2=="OpenPipeline/setup.html"{print $1}' "$manifest")
  fi
  if [[ -e "$out" && "$force" != 1 && ( -z "$prev" || "$(git hash-object --no-filters "$out")" != "$prev" ) ]]; then
    printf 'Сохранена локальная версия %s. Пересобрать: bash OpenPipeline/pipeline setup --html --force\n' "$out" >&2
    return 0
  fi
  # Only allow public display fields. Never serialize the whole config or raw probe responses.
  data=$(jq -cr --argjson report "$report" '
    def public: if type!="string" or test("://|github_pat_|gh[pousr]_|bearer |token[=:]|secret[=:]|(^| )sk-";"i")
      then "скрыто" else . end;
    {project,human,default_branch,temp_slug,mode:.checks.mode}|map_values(public)|
    .+$report|tojson|@html' <<<"$CONFIG_JSON") || return 1
  tmp=$(mktemp "$out.XXXXXX") || return 1
  jq -Rrs --arg data "$data" 'split("@@SETUP@@")|if length==2 then join($data) else error("setup template") end' \
    "$SCRIPT_DIR/setup.template.html" >"$tmp" && mv "$tmp" "$out" || return 1
  if [[ "$out" == "$target" ]]; then
    hash=$(git hash-object --no-filters "$out") || return 1
    tmp=$(mktemp "$manifest.XXXXXX") || return 1
    if [[ -f "$manifest" ]]; then awk '$2!="OpenPipeline/setup.html"' "$manifest" >"$tmp" || return 1; fi
    printf '%s  OpenPipeline/setup.html\n' "$hash" >>"$tmp" && mv "$tmp" "$manifest" || return 1
  fi
  printf 'Панель: %s\n' "$out"
}

cmd_setup() {
  local action=wizard json=0 force=0 out="$SCRIPT_DIR/setup.html" checks="" harness="" orca="" interactive=1 report
  local SETUP_BOT=pipeline
  [[ $# == 0 ]] || interactive=0
  while (($#)); do
    case "$1" in
      --check) action=check ;;
      --html) action=html ;;
      --json) json=1 ;;
      --force) force=1 ;;
      --non-interactive) interactive=0 ;;
      --orca) orca=yes ;;
      --no-orca) orca=no ;;
      --checks|--harness|--out|--bot)
        [[ -n "$2" ]] || die "setup: укажи значение $1"
        case "$1" in
          --checks) checks=$2 ;; --harness) harness=$2 ;; --out) out=$2 ;; --bot) SETUP_BOT=$2 ;;
        esac
        shift ;;
      *) die "setup: неизвестный параметр" ;;
    esac
    shift
  done
  if [[ "$interactive" == 1 ]]; then
    read -rp "Где проверять PR? github / self-hosted / local [оставить текущий]: " checks || return 1
    read -rp "Добавить адаптер? opencode / codex / claude / antigravity / all [без изменений]: " harness || return 1
    read -rp "Настроить бота Orca и webhook на GitHub? [y/N]: " orca || return 1
  fi
  if [[ "$orca" == no ]]; then local SETUP_SKIP_ORCA=1; fi
  if [[ "$action" != check ]]; then
    case "$harness" in ""|codex|claude|opencode|antigravity|all) ;; *) die "setup: неверный адаптер" ;; esac
    if [[ -n "$checks" ]]; then setup_config set checks.mode "$checks" || return 1; fi
    if [[ -n "$harness" ]]; then
      (
        set -e
        local ROOT="$PIPELINE_ROOT" TARGET="$PIPELINE_ROOT"
        if [[ -f "$SCRIPT_DIR/harness/adapters.sh" ]]; then
          source "$SCRIPT_DIR/harness/adapters.sh" || exit 1
        elif [[ -f "$ROOT/.github/workflows/template-ci.yml" ]]; then
          source "$ROOT/install.sh" || exit 1
        else
          die "setup: обнови OpenPipeline для установки адаптеров"
        fi
        copy_file() {
          [[ -e "$2" ]] && return 0
          mkdir -p "$(dirname "$2")" && cp -p "$1" "$2"
        }
        write_agents_common 0 || exit 1
        for adapter in codex claude opencode antigravity; do
          if [[ "$harness" == "$adapter" || "$harness" == all ]]; then "write_${adapter}_adapter" 0 || exit 1; fi
        done
      ) >/dev/null || return 1
    fi
    if [[ "$orca" =~ ^(y|Y|yes|да)$ ]]; then cmd_orca_setup --bot "$SETUP_BOT" || return 1; fi
  fi
  report=$(setup_report) || return 1
  if [[ "$action" == check ]]; then
    if [[ "$json" == 1 ]]; then printf '%s\n' "$report"
    else
      jq -r '.status|to_entries[]|.key+"  "+({ok:"готово",missing:"отсутствует",attention:"нужна настройка",unknown:"не проверено",optional:"не подключено"}[.value])' <<<"$report"
    fi
    jq -e .ok >/dev/null <<<"$report"
    return
  fi
  setup_valid <<<"$CONFIG_JSON" || die "setup: проверь pipeline.config.json"
  jq -r '"Адаптеры: "+.adapters+" · Готово: "+([.status[]|select(.=="ok")]|length|tostring)+" · Требуют настройки: "+([.status[]|select(.=="missing" or .=="attention")]|length|tostring)' <<<"$report"
  setup_render "$out" "$force" "$report"
}
