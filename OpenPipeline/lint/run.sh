#!/usr/bin/env bash

lint_valid_guides() {
  jq -e 'type == "array" and all(.[]; type == "string" and
    test("^https?://[^/@[:space:][:cntrl:]]+([/?#][^[:space:][:cntrl:]]*)?$"))' >/dev/null
}

lint_valid_files() {
  jq -e 'type == "array" and all(.[]; type == "string" and length > 0 and
    (test("[:\\\\[:cntrl:]]|(^|/)(\\.|\\.\\.|\\.git)(/|$)|^/|/$|//") | not))' >/dev/null
}

lint_candidates() (
  cd "$PIPELINE_ROOT" || exit 1
  git ls-files -z --cached --others --exclude-standard -- \
    ":(glob)**/Cargo.toml" ":(glob)**/*.ts" ":(glob)**/*.tsx" \
    ":(glob)**/*.mts" ":(glob)**/*.cts" ":(glob)**/tsconfig*.json" \
    ":(exclude,glob)OpenPipeline/**" |
    jq -Rsc 'split("\u0000") | unique | {
      rust: map(select(test("(^|/)Cargo\\.toml$"))),
      typescript: any(.[]; test("\\.(ts|tsx|mts|cts)$|(^|/)tsconfig[^/]*\\.json$"))
    }'
)

cmd_lint() (
  local guides hook="$PIPELINE_ROOT/OpenPipeline/lint.project.sh"
  local rules="$PIPELINE_ROOT/OpenPipeline/lint.project.md" candidates
  guides=$(jq -c '.lint.guides' <<<"$CONFIG_JSON") || exit 1
  guides=${guides%$'\r'}
  lint_valid_guides <<<"$guides" || die 'lint.guides должен содержать массив ссылок на гайды.'
  cd "$PIPELINE_ROOT" || exit 1

  case "${1:-}" in
    plan)
      [[ $# == 1 ]] || die 'Используй p lint plan.'
      candidates=$(lint_candidates) || exit 1
      cat "$SCRIPT_DIR/lint/setup.md" || exit 1
      printf '\nНастройки проекта и признаки стека (JSON)\n\n'
      jq -n --argjson guides "$guides" --argjson candidates "$candidates" \
        '{guides:$guides,candidates:$candidates}'
      exit $? ;;
    ""|--initialize)
      [[ $# -le 1 ]] || die 'Используй p lint или p lint plan.' ;;
    *) die 'Используй p lint или p lint plan.' ;;
  esac

  if [[ ! -e "$hook" && ! -L "$hook" && ! -e "$rules" && ! -L "$rules" && "$guides" == '[]' ]]; then
    if [[ "${1:-}" == --initialize ]]; then
      candidates=$(lint_candidates) || exit 1
      jq -e '(.rust | length) == 0 and (.typescript | not)' <<<"$candidates" >/dev/null ||
        die 'Настрой проверки Rust/TypeScript по p lint plan перед завершением инициализации.'
    fi
    printf 'Проверки стиля проекта ещё не настроены.\n'
    exit 0
  fi

  [[ -s "$hook" && -f "$hook" && ! -L "$hook" && -s "$rules" && -f "$rules" && ! -L "$rules" ]] ||
    die 'Нужны OpenPipeline/lint.project.sh и OpenPipeline/lint.project.md. См. p lint plan.'
  exec bash "$hook"
)
