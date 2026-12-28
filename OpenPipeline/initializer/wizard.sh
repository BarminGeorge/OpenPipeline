#!/usr/bin/env bash

initializer_menu() {
  local title=$1 selected=$2 hint=$3 i key suffix number first last
  shift 3
  if ((selected < 1 || selected > $#)); then selected=1; fi

  while true; do
    [[ "$wizard_tty" == false ]] || printf '\033[H\033[2J'
    printf '\n%s\n────────────────────────────────────────\n' "$title"
    first=1
    last=$#
    if [[ "$wizard_tty" == true ]] && (($# > 14)); then
      first=$((selected > 7 ? selected - 7 : 1))
      ((first <= $# - 13)) || first=$(($# - 13))
      last=$((first + 13))
      printf '  Варианты %d–%d из %d\n' "$first" "$last" "$#"
    fi
    for ((i=first; i<=last; i++)); do
      if [[ "$wizard_tty" == true && "$i" == "$selected" ]]; then
        printf '  \033[7m› %2d  %s\033[0m\n' "$i" "${!i}"
      else
        printf '    %2d  %s\n' "$i" "${!i}"
      fi
    done
    printf '\n%s\n' "$hint"
    if [[ "$wizard_tty" == true ]]; then
      printf '↑/↓ — строка  ·  цифры — номер  ·  Enter — выбрать  ·  Esc — назад/выход\n> '
      IFS= read -rsn1 key || return 1
      case "$key" in
        $'\e')
          IFS= read -rsn2 -t 0.3 suffix || return 1
          case "$suffix" in
            '[A'|'OA') selected=$((selected > 1 ? selected - 1 : $#)) ;;
            '[B'|'OB') selected=$((selected < $# ? selected + 1 : 1)) ;;
          esac
          continue ;;
        [0-9])
          number=$key
          if (($# > 9)); then
            printf '%s' "$number"
            IFS= read -r suffix || return 1
            number+=$suffix
          fi
          if [[ "$number" =~ ^[1-9][0-9]{0,5}$ ]] && ((number <= $#)); then
            if (($# > 9)); then wizard_choice=$number; return 0; fi
            selected=$number
          fi
          continue ;;
      esac
    else
      printf 'Номер — выбрать  ·  Enter — текущий пункт  ·  q — назад/выход\n> '
      IFS= read -r key || return 1
    fi
    case "$key" in
      '') wizard_choice=$selected; return 0 ;;
      q|Q) return 1 ;;
      *)
        if [[ "$key" =~ ^[1-9][0-9]{0,5}$ ]] && ((key <= $#)); then wizard_choice=$key; return 0; fi ;;
    esac
  done
}

initializer_choice_label() {
  printf '%s' "$1"
  [[ "$2" != "$3" ]] || printf ' (default)'
}

initializer_find_choice() {
  local selected=$1 i
  shift
  for ((i=1; i<=$#; i++)); do
    if [[ "${!i}" == "$selected" ]]; then printf '%s' "$i"; return; fi
  done
  printf '1'
}

initializer_toggle() {
  local label=$1 current=$2 default=$3
  local -a values=(true false)
  initializer_menu "$label" "$(initializer_find_choice "$current" "${values[@]}")" 'Выбери значение.' \
    "$(initializer_choice_label Вкл true "$default")" "$(initializer_choice_label Выкл false "$default")" ||
    return 1
  wizard_value=${values[wizard_choice-1]}
}

initializer_wizard() (
  local h=codex model="" github=true publish=true include_files=true
  local checks default_checks state title status i cli revision target notice="" guides input candidate
  local wizard_tty=false wizard_choice wizard_value active=8
  local -a harnesses=(codex) names=('Codex Desktop (default)') models=() rows
  local -a checks_modes=(github self-hosted local) checks_names=()
  local -A display=([codex]='Codex Desktop' [opencode]=OpenCode [claude]='Claude Code' [antigravity]=Antigravity)
  local -A check_display=([github]='GitHub Actions' [self-hosted]='Свой runner' [local]=Локально)
  local -A flag=([true]=Вкл [false]=Выкл)

  default_checks=$(jq -r '.checks.mode' <<<"$CONFIG_JSON") || exit 1
  [[ -n "${check_display[$default_checks]:-}" ]] || default_checks=github
  checks=$default_checks
  guides=$(jq -c '.lint.guides' <<<"$CONFIG_JSON") || exit 1
  if [[ -f "$INIT_STATE" ]]; then
    state=$(initializer_state_read) || exit 1
    jq -e '.next==0 or .next==5' <<<"$state" >/dev/null || die 'Настройка уже началась. Продолжи через p init.'
    IFS=$'\t' read -r h checks github publish include_files < <(
      jq -r '[.harness,.checks,.github,.publish,.includeFiles] | @tsv' <<<"$state" | tr -d '\r')
    model=$(jq -r '.model // ""' <<<"$state")
    if jq -e '.next == 0 and has("lintGuides")' <<<"$state" >/dev/null; then
      guides=$(jq -c '.lintGuides' <<<"$state") || exit 1
    fi
  fi
  for title in opencode claude antigravity; do
    cli=$title
    [[ "$title" != antigravity ]] || cli=agy
    if command -v "$cli" >/dev/null; then harnesses+=("$title"); names+=("${display[$title]}"); fi
  done
  for title in "${checks_modes[@]}"; do
    checks_names+=("$(initializer_choice_label "${check_display[$title]}" "$title" "$default_checks")")
  done
  target=$(initializer_publish_target)
  if [[ -t 0 && -t 1 ]]; then
    wizard_tty=true
    printf '\033[?1049h'
    trap 'printf "\033[?1049l"' EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM
  fi

  while true; do
    if [[ "$h" == codex ]]; then title='В Codex Desktop (default)'; else title=${model:-Выбери модель}; fi
    status="—"
    if [[ "$github" == true ]]; then
      status=$(initializer_choice_label "${flag[$publish]}" "$publish" true)
      [[ -z "$target" || "$publish" != true ]] || status+=" · $target"
    fi
    rows=(
      "Среда                  $(initializer_choice_label "${display[$h]}" "$h" codex)"
      "Модель                 $title"
      "Проверки               $(initializer_choice_label "${check_display[$checks]}" "$checks" "$default_checks")"
      "GitHub и Project       $(initializer_choice_label "${flag[$github]}" "$github" true)"
      "Push в origin          $status"
      "Файлы в первый коммит   $(initializer_choice_label "${flag[$include_files]}" "$include_files" true)"
      "Гайды стиля            $(jq -r 'if length == 0 then "Google (default)" else join(" ") end' <<<"$guides" | tr -d '\r')"
      "Подтвердить"
    )
    initializer_menu "OpenPipeline · $PROJECT" "$active" "${notice:-Выбери настройку или подтверди запуск.}" "${rows[@]}" || exit 0
    active=$wizard_choice
    notice=""
    case "$active" in
      1)
        if initializer_menu 'Среда' "$(initializer_find_choice "$h" "${harnesses[@]}")" 'Выбери приложение.' "${names[@]}"; then
          revision=${harnesses[wizard_choice-1]}
          if [[ "$revision" != "$h" ]]; then h=$revision; model=""; fi
        fi ;;
      2)
        if [[ "$h" == codex ]]; then notice='Модель выбирается в Codex Desktop.'; continue; fi
        printf '\nЗагружаю модели…\n'
        mapfile -t models < <(initializer_catalog live "$h" | jq -r --arg h "$h" '.[$h][]?' | tr -d '\r')
        if ((${#models[@]} == 0)); then notice='Список моделей пуст. Проверь вход в CLI.'; continue; fi
        if initializer_menu 'Модель' "$(initializer_find_choice "$model" "${models[@]}")" 'Выбери модель.' "${models[@]}"; then
          model=${models[wizard_choice-1]}
        fi ;;
      3)
        if initializer_menu 'Проверки' "$(initializer_find_choice "$checks" "${checks_modes[@]}")" 'Выбери режим проверок.' "${checks_names[@]}"; then
          checks=${checks_modes[wizard_choice-1]}
        fi ;;
      4) if initializer_toggle 'GitHub и Project' "$github" true; then github=$wizard_value; fi ;;
      5)
        if [[ "$github" != true ]]; then notice='Сначала включи GitHub.'
        elif initializer_toggle 'Push в origin' "$publish" true; then publish=$wizard_value; fi ;;
      6) if initializer_toggle 'Файлы в первый коммит' "$include_files" true; then include_files=$wizard_value; fi ;;
      7)
        printf '\nВведи ссылки через пробел. Пустая строка включает гайды Google.\n> '
        IFS= read -r input || exit 0
        candidate=$(jq -cn --arg urls "$input" '$urls | [scan("[^[:space:]]+")]') || exit 1
        if lint_valid_guides <<<"$candidate"; then guides=$candidate
        else notice='Укажи ссылки по HTTP или HTTPS.'; fi ;;
      8)
        if [[ "$h" == codex ]]; then model=""; fi
        if [[ "$h" != codex && -z "$model" ]]; then notice='Сначала выбери модель.'; active=2; continue; fi
        if [[ "$github" != true ]]; then publish=false; fi
        if [[ "$wizard_tty" == true ]]; then printf '\033[?1049l'; trap - EXIT INT TERM; fi
        initializer_prepare "$h" "$model" "$checks" "$github" "$publish" "$include_files" "$guides" || exit 1
        initializer_resume
        exit $? ;;
    esac
  done
)
