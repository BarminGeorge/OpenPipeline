#!/usr/bin/env bash

INIT_STATE="$SCRIPT_DIR/.initialization.json"
INIT_STEPS=(local github verify commit push)

initializer_lock() {
  local lock="$INIT_STATE.lock" pid=$BASHPID owner
  if (set -o noclobber; printf '%s\n' "$pid" >"$lock") 2>/dev/null; then return; fi
  [[ ! -L "$lock" ]] && read -r owner <"$lock" && [[ "$owner" =~ ^[1-9][0-9]*$ ]] ||
    die 'Инициализация занята. Повтори попытку через несколько секунд.'
  if kill -0 "$owner" 2>/dev/null; then die 'Другой шаг инициализации ещё выполняется.'; fi
  [[ $(<"$lock") == "$owner" ]] && rm -f -- "$lock" &&
    (set -o noclobber; printf '%s\n' "$pid" >"$lock") 2>/dev/null ||
    die 'Инициализация занята. Повтори попытку через несколько секунд.'
}

initializer_unlock() {
  local lock="$INIT_STATE.lock"
  if [[ -f "$lock" && ! -L "$lock" && $(<"$lock") == "$BASHPID" ]]; then rm -f -- "$lock"; fi
}

initializer_state_write() {
  local tmp
  umask 077
  tmp=$(mktemp "$INIT_STATE.XXXXXX") || return 1
  if ! cat >"$tmp" || ! jq -e 'type=="object"' "$tmp" >/dev/null || ! mv -f -- "$tmp" "$INIT_STATE"; then
    rm -f -- "$tmp"
    return 1
  fi
}

initializer_state_read() {
  [[ -f "$INIT_STATE" && ! -L "$INIT_STATE" ]] || die 'Сначала подтверди настройки в p init.'
  jq -ec '
    select(.harness|IN("codex","opencode","claude","antigravity")) |
    select(if .harness=="codex" and .model=="" then true
      else (.model|type=="string" and test("^[a-zA-Z0-9][a-zA-Z0-9._:/+-]{0,119}$")) end) |
    select(.checks|IN("github","self-hosted","local")) |
    select([.github,.publish,.includeFiles]|all(type=="boolean")) |
    select(.next|IN(0,1,2,3,4,5))
  ' "$INIT_STATE" || die 'Не удалось прочитать состояние инициализации.'
}

initializer_prepare() (
  local h=$1 model=$2 checks=$3 github=$4 publish=$5 include_files=$6 previous guides
  [[ $# == 6 || $# == 7 ]] || die 'Ожидаются параметры мастера.'
  guides=${7:-$(jq -c '.lint.guides' <<<"$CONFIG_JSON")}
  lint_valid_guides <<<"$guides" || die 'Укажи ссылки на гайды по HTTP или HTTPS.'
  [[ ! -L "$INIT_STATE" ]] || die 'Недопустимый путь к состоянию инициализации.'
  initializer_lock || exit 1
  trap 'initializer_unlock' EXIT
  if [[ -f "$INIT_STATE" ]]; then
    previous=$(initializer_state_read) || exit 1
    jq -e '.next==0 or .next==5' <<<"$previous" >/dev/null ||
      die 'Часть шагов уже завершена. Продолжи настройку через p init.'
  fi
  case "$checks" in github|self-hosted|local) ;; *) die 'Неизвестный режим проверок.' ;; esac
  jq -ne --argjson github "$github" --argjson publish "$publish" --argjson include "$include_files" '
    [$github,$publish,$include]|all(type=="boolean")
  ' >/dev/null || die 'Неверные параметры мастера.'
  [[ "$publish" == false || "$github" == true ]] || die 'Для push включи GitHub.'
  if [[ "$h" != codex || -n "$model" ]]; then initializer_select_model "$h" "$model" || exit 1; fi
  jq -cn --arg h "$h" --arg m "$model" --arg checks "$checks" --argjson github "$github" \
    --argjson publish "$publish" --argjson include "$include_files" --argjson guides "$guides" \
    '{harness:$h, model:$m, checks:$checks, github:$github, publish:$publish, includeFiles:$include, lintGuides:$guides, next:0}' |
    initializer_state_write
)

initializer_tasks() {
  local next=$1 i label launcher=p
  case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) launcher=p.cmd ;; esac
  local -a labels=(
    'Подготовить Git и адаптеры'
    'Настроить GitHub и Project, если включено'
    'Проверить проект'
    'Создать коммит'
    'Отправить коммит, если включено, и проверить результат'
  )
  for i in "${!INIT_STEPS[@]}"; do
    if ((i < next)); then
      printf -- '- [x] %s\n' "${labels[$i]}"
    else
      printf -- '- [ ] %s — `%s initialize --step %s`\n' "${labels[$i]}" "$launcher" "${INIT_STEPS[$i]}"
    fi
  done
}

initializer_exclude_state() {
  local exclude
  exclude=$(git rev-parse --git-path info/exclude) || return 1
  mkdir -p "${exclude%/*}" || return 1
  if ! grep -Fxq '/OpenPipeline/.initialization.json*' "$exclude" 2>/dev/null; then
    printf '\n/OpenPipeline/.initialization.json*\n' >>"$exclude"
  fi
}

initializer_commit() {
  local include_files=$1 github=$2 identity actor email lint_files file
  local -a options=() files=(OpenPipeline .github)
  local -a exclusions=(
    ':(exclude,glob)**/.env*' ':(exclude,glob)**/*.pem' ':(exclude,glob)**/*.key'
    ':(exclude,glob)**/*.p12' ':(exclude,glob)**/*.pfx' ':(exclude,glob)**/.npmrc'
    ':(exclude,glob)**/node_modules/**' ':(exclude,glob)**/.venv/**'
    ':(exclude,glob)**/.initialization.json*'
  )
  git symbolic-ref --quiet HEAD >/dev/null || die 'Для коммита переключись на ветку.'
  if [[ "$include_files" == true ]] && ! git rev-parse --verify HEAD >/dev/null 2>&1; then
    files=(.)
  elif [[ -f OpenPipeline/lint.project.sh && -f OpenPipeline/lint.project.md ]]; then
    lint_files=$(jq -c '.lint.files' <<<"$CONFIG_JSON") || return 1
    lint_valid_files <<<"$lint_files" || die 'lint.files должен содержать относительные пути к файлам проекта.'
    while IFS= read -r file; do
      file=${file%$'\r'}
      [[ -f "$file" && ! -L "$file" ]] || die "Файл настроек стиля недоступен: $file"
      files+=(":(literal)$file")
    done < <(jq -r '.[]' <<<"$lint_files")
    if [[ "$CONFIG_FILE" == "$PIPELINE_ROOT/pipeline.config.json" ]]; then files+=(pipeline.config.json); fi
  fi
  git add --all -- "${files[@]}" "${exclusions[@]}" || return 1
  if git diff --cached --quiet -- "${files[@]}" "${exclusions[@]}"; then
    git rev-parse --verify HEAD >/dev/null || die 'Нет файлов для первого коммита.'
    printf 'Коммит уже готов.\n'
    return
  fi
  if ! git var GIT_AUTHOR_IDENT >/dev/null 2>&1 || ! git var GIT_COMMITTER_IDENT >/dev/null 2>&1; then
    [[ "$github" == true ]] || die 'Укажи Git user.name и user.email и повтори шаг.'
    identity=$(gh api user --jq '[.login, ((.id | tostring) + "+" + .login + "@users.noreply.github.com")] | @tsv' 2>/dev/null) ||
      die 'Укажи Git user.name и user.email и повтори шаг.'
    IFS=$'\t' read -r actor email <<<"${identity%$'\r'}"
    [[ "$actor" =~ ^[a-zA-Z0-9_-]+$ && "$email" =~ ^[0-9]+\+[a-zA-Z0-9_-]+@users\.noreply\.github\.com$ ]] ||
      die 'Укажи Git user.name и user.email и повтори шаг.'
    options=(-c "user.name=$actor" -c "user.email=$email")
  fi
  git "${options[@]}" commit --only -m "Initialize OpenPipeline" -- "${files[@]}" "${exclusions[@]}"
}

initializer_origin_hash() {
  local url
  url=$(git remote get-url --push --all origin) || die 'Подключи origin для отправки коммита.'
  [[ -n "$url" && "$url" != *$'\n'* ]] || die 'Для автоматического push у origin должен быть один адрес.'
  printf '%s\n' "$url" | git hash-object --stdin
}

initializer_publish_target() {
  local url branch repo
  url=$(git remote get-url --push origin 2>/dev/null) || return 0
  case "$url" in
    https://github.com/*) repo=${url#https://github.com/} ;;
    git@github.com:*) repo=${url#git@github.com:} ;;
    ssh://git@github.com/*) repo=${url#ssh://git@github.com/} ;;
    *) return 0 ;;
  esac
  repo=${repo%.git}
  [[ "$repo" =~ ^[a-zA-Z0-9_-]+/[a-zA-Z0-9_.-]+$ ]] || return 0
  branch=$(git symbolic-ref --quiet --short HEAD 2>/dev/null) || return 0
  printf '%s → %s' "$repo" "$branch"
}

initializer_push() {
  local commit=$1 branch=$2 origin_hash=$3 remote_head url
  local -a credentials=()
  [[ "$branch" == refs/heads/* && "$branch" == "$(git symbolic-ref --quiet HEAD)" &&
    "$commit" == "$(git rev-parse --verify HEAD)" && "$origin_hash" == "$(initializer_origin_hash)" ]] ||
    die 'Ветка, коммит или адрес origin изменились после коммита. Восстанови их перед повторным запуском.'
  url=$(git remote get-url --push origin) || return 1
  if [[ "$url" == https://github.com/* ]]; then
    credentials=(-c credential.https://github.com.helper= -c 'credential.https://github.com.helper=!gh auth git-credential')
  fi
  git "${credentials[@]}" push --set-upstream origin "HEAD:$branch" || die 'Push не прошёл. Исправь причину и повтори p init.'
  remote_head=$(git "${credentials[@]}" ls-remote --exit-code "$url" "$branch") || die 'Не удалось проверить ветку после push.'
  [[ "${remote_head%%$'\t'*}" == "$commit" ]] || die 'Ветка origin не совпадает с локальным коммитом.'
  printf 'Коммит %s подтверждён в origin/%s.\n' "${commit:0:12}" "${branch#refs/heads/}"
}

initializer_next() (
  local expected=${1:-} state next h model github publish checks include_files report dir="" commit branch origin_hash step guides
  cd "$PIPELINE_ROOT" || exit 1
  initializer_lock || exit 1
  trap 'initializer_unlock; if [[ -n "$dir" ]]; then rm -rf "$dir"; fi' EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
  state=$(initializer_state_read) || exit 1
  next=$(jq -r '.next' <<<"$state")
  step=${INIT_STEPS[$next]:-done}
  [[ -z "$expected" || "$expected" == "$step" ]] ||
    die "Следующий шаг: $step. Команда шага $expected не выполнена."
  h=$(jq -r '.harness' <<<"$state")
  model=$(jq -r 'if .harness=="codex" then "" else .model end' <<<"$state")
  github=$(jq -r '.github' <<<"$state")
  publish=$(jq -r '.publish' <<<"$state")
  checks=$(jq -r '.checks' <<<"$state")
  include_files=$(jq -r '.includeFiles' <<<"$state")

  case "$step" in
    local)
      initializer_local "$h" "$model" "$checks" || exit 1
      guides=$(jq -c '.lintGuides // null' <<<"$state") || exit 1
      guides=${guides%$'\r'}
      if [[ "$guides" != null ]]; then setup_config set lint.guides "$guides" || exit 1; fi
      initializer_exclude_state || exit 1 ;;
    github)
      if [[ "$github" == true ]]; then
        dir=$(mktemp -d) || exit 1
        source "$SCRIPT_DIR/initializer/github.sh" || exit 1
        initializer_github "$dir" || exit 1
      else
        printf 'В мастере выбран локальный режим без GitHub.\n'
      fi ;;
    verify)
      initializer_check_instructions || exit 1
      report=$(SETUP_SKIP_ORCA=1 setup_report) || exit 1
      jq -e --argjson github "$github" '.status.git=="ok" and .status.config!="missing" and
        .status.harness=="ok" and (if $github then .status.remote=="ok" and .status.project=="ok" else true end)' \
        <<<"$report" >/dev/null || die 'Проверка Git, конфигурации, адаптера или GitHub Project не прошла.'
      if jq -e 'has("lintGuides")' <<<"$state" >/dev/null; then cmd_lint --initialize || exit 1; fi
      printf 'Проверки OpenPipeline пройдены.\n' ;;
    commit)
      origin_hash=""
      if [[ "$publish" == true ]]; then origin_hash=$(initializer_origin_hash) || exit 1; fi
      initializer_commit "$include_files" "$github" || exit 1
      commit=$(git rev-parse --verify HEAD) || exit 1
      branch=$(git symbolic-ref --quiet HEAD) || exit 1
      state=$(jq -c --arg commit "$commit" --arg branch "$branch" --arg origin "$origin_hash" \
        '. + {commit:$commit,branch:$branch,origin:$origin}' <<<"$state") || exit 1 ;;
    push)
      if [[ "$publish" == true ]]; then
        commit=$(jq -er '.commit' <<<"$state") || exit 1
        branch=$(jq -er '.branch' <<<"$state") || exit 1
        origin_hash=$(jq -er '.origin' <<<"$state") || exit 1
        initializer_push "$commit" "$branch" "$origin_hash" || exit 1
      else
        printf 'Коммит сохранён локально. Отправка отключена в мастере.\n'
      fi ;;
    done) printf 'Инициализация завершена.\n'; exit 0 ;;
  esac
  jq -c '.next += 1' <<<"$state" | initializer_state_write || exit 1
  initializer_tasks "$((next + 1))"
  if ((next == 4)); then printf 'Инициализация завершена.\n'; fi
)

initializer_open_codex_desktop() {
  local prompt=$1 root="$PIPELINE_ROOT" link
  if command -v cygpath >/dev/null; then root=$(cygpath -w "$root") || return 1; fi
  link=$(jq -nr --arg path "$root" --arg prompt "$prompt" '
    "codex://threads/new?path=\($path|@uri)&prompt=\($prompt|@uri)"
  ') || return 1
  case "$(uname -s)" in
    MINGW*|MSYS*|CYGWIN*)
      local script
      script=$(cygpath -w "$SCRIPT_DIR/initializer/desktop.ps1") || return 1
      powershell.exe -NoProfile -File "$script" "$link" || return 1 ;;
    Darwin) open "$link" || return 1 ;;
    *) die 'Для варианта Codex Desktop открой проект в приложении на Windows или macOS.' ;;
  esac
  printf 'Открыл Codex Desktop. Отправь подготовленный чек-лист в чате.\n'
}

initializer_resume() (
  local state next h model prompt help config
  cd "$PIPELINE_ROOT" || exit 1
  state=$(initializer_state_read) || exit 1
  next=$(jq -r '.next' <<<"$state")
  ((next < 5)) || { printf 'Инициализация уже завершена.\n'; exit 0; }
  h=$(jq -r '.harness' <<<"$state")
  model=$(jq -r '.model' <<<"$state")
  prompt=$(cat "$SCRIPT_DIR/initializer/chat.md"; printf '\n\n'; initializer_tasks "$next")
  if ((next == 4)) && jq -e '.publish' <<<"$state" >/dev/null; then
    local target commit
    target=$(initializer_publish_target)
    commit=$(jq -r '.commit // ""' <<<"$state")
    if [[ -n "$target" && "$commit" =~ ^[0-9a-f]{40,64}$ ]]; then
      prompt+=$(printf '\n\nPush: коммит %s · %s.' "${commit:0:12}" "$target")
    fi
  fi
  case "$h" in
    codex)
      if [[ -n "$model" ]]; then printf 'Модель из предыдущей настройки: %s. Выбери её в чате.\n' "$model"; fi
      initializer_open_codex_desktop "$prompt"
      exit $? ;;
    opencode)
      local -a args=()
      help=$(opencode --help 2>&1) || exit 1
      if [[ "$help" == *--standalone* ]]; then args=(--standalone); fi
      if [[ "$help" == *--model* ]]; then
        args+=(--model "$model")
      else
        config=${OPENCODE_CONFIG_CONTENT:-}
        OPENCODE_CONFIG_CONTENT=$(jq -ce --arg model "$model" 'objects | .model=$model' <<<"$config" 2>/dev/null) ||
          OPENCODE_CONFIG_CONTENT=$(jq -cn --arg model "$model" '{model:$model}')
        export OPENCODE_CONFIG_CONTENT
      fi
      opencode "${args[@]}" --prompt "$prompt" ;;
    claude) claude --model "$model" "$prompt" ;;
    antigravity) agy --model "$model" --prompt-interactive "$prompt" ;;
  esac
  local result=$?
  state=$(initializer_state_read) || exit 1
  if jq -e '.next<5' <<<"$state" >/dev/null; then
    printf 'Настройки и прогресс сохранены. Продолжить: p init\n'
  fi
  return "$result"
)
