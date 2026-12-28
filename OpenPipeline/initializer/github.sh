#!/usr/bin/env bash

initializer_project_data() {
  gh api graphql -f id="$1" -f query='
    query($id: ID!) {
      node(id: $id) { ... on ProjectV2 {
        repositories(first: 100) { nodes { nameWithOwner } }
        fields(first: 100) { nodes {
          ... on ProjectV2Field { id name dataType }
          ... on ProjectV2SingleSelectField { id name dataType options { id name color description } }
        } }
      } }
    }' | jq -e '.data.node | objects'
}

initializer_github() (
  local slug owner repo account existing_url meta number id project_data fields spec name options field missing tmp
  local -a repo_args=()
  local file=.github/project.json
  cd "$PIPELINE_ROOT" || exit 1
  gh auth status --hostname github.com >/dev/null 2>&1 || die 'Войди в GitHub через gh auth login и повтори запуск.'
  export GH_HOST=github.com
  if ! git remote get-url origin >/dev/null 2>&1 && [[ -z "$REPO${GH_REPO:-}" ]]; then
    repo=${PIPELINE_ROOT##*/}
    [[ "$repo" =~ ^[a-zA-Z0-9_][a-zA-Z0-9_.-]*$ ]] || die 'Подключи origin с корректным именем репозитория GitHub.'
    account=$(gh api user --jq .login) || die 'Не удалось определить текущий аккаунт GitHub.'
    account=${account%$'\r'}
    [[ "$account" =~ ^[a-zA-Z0-9_-]+$ ]] || die 'Не удалось определить текущий аккаунт GitHub.'
    slug="$account/$repo"
    existing_url=$(gh repo view "$slug" --json isPrivate,url --jq 'select(.isPrivate) | .url' 2>/dev/null) || existing_url=""
    existing_url=${existing_url%$'\r'}
    if [[ "${existing_url,,}" == "https://github.com/${slug,,}" ]]; then
      git remote add origin "$existing_url.git" || die 'Не удалось подключить существующий приватный репозиторий.'
    else
      gh repo create "$slug" --private --source=. --remote=origin >/dev/null ||
        die "Не удалось создать приватный репозиторий $slug. Проверь имя, права и существующий репозиторий."
    fi
  fi
  [[ -z "$REPO" ]] || repo_args=("$REPO")
  slug=$(gh repo view "${repo_args[@]}" --json nameWithOwner,url \
    --jq 'select(.url | startswith("https://github.com/")) | .nameWithOwner') || exit 1
  slug=${slug%$'\r'}
  [[ "$slug" =~ ^[a-zA-Z0-9_-]+/[a-zA-Z0-9_.-]+$ ]] || die 'Не удалось определить репозиторий на github.com.'
  owner=${slug%/*}
  repo=${slug#*/}

  if [[ -e "$file" || -L "$file" ]]; then
    [[ ! -L "$file" ]] || die 'Проверь путь .github/project.json.'
    number=$(jq -er --arg repo "$repo" --arg owner "$owner" \
      'select(.repo==$repo and (.owner|type)=="string" and (.owner|ascii_downcase)==($owner|ascii_downcase))
       | .number | numbers | select(.>0 and .==floor)' "$file") ||
      die 'Проверь привязку в .github/project.json.'
  else
    meta=$(gh project list --owner "$owner" --limit 1000 --format json) ||
      die 'Не удалось получить проекты. Проверь права GitHub Projects (gh auth refresh -s project).'
    number=$(jq -er --arg title "OpenPipeline · $repo" '
      [.projects[] | select(.title==$title and .closed!=true)] |
      if length==0 then "" elif length==1 then .[0].number else error("ambiguous project") end' <<<"$meta") ||
      die 'У владельца несколько Projects с одинаковым названием.'
    if [[ -z "$number" ]]; then
      gh project create --owner "$owner" --title "OpenPipeline · $repo" --format json >"$1/project" ||
        die 'Не удалось создать GitHub Project. Проверь права владельца репозитория.'
      number=$(jq -er '.number | numbers' "$1/project") || exit 1
    fi
  fi
  meta=$(gh project view "$number" --owner "$owner" --format json) || die 'Не удалось проверить GitHub Project.'
  id=$(jq -er 'select(.closed!=true) | .id | strings | select(length>0)' <<<"$meta") || exit 1
  if [[ -f "$file" ]]; then
    jq -e --arg id "$id" '.id==$id' "$file" >/dev/null || die 'ID GitHub Project не совпадает с .github/project.json.'
  fi
  spec=$(jq -er '.fields | to_entries[] | [.key, ((.value.options // {}) | keys_unsorted | join(","))] | join("\t")' .github/project.json.example) || exit 1
  spec=${spec//$'\r'/}
  project_data=$(initializer_project_data "$id") || die 'Не удалось прочитать поля GitHub Project.'
  fields=$(jq -e '.fields.nodes | arrays' <<<"$project_data") || exit 1
  while IFS=$'\t' read -r name options; do
    local type=TEXT
    [[ "$name" != Wave ]] || type=NUMBER
    [[ -z "$options" ]] || type=SINGLE_SELECT
    field=$(jq -ce --arg name "$name" '[.[] | select(.name==$name)] |
      if length<=1 then .[0] else error("duplicate field") end | . // {}' <<<"$fields") ||
      die "Несколько полей GitHub Project с именем $name."
    if [[ "$field" == '{}' ]]; then
      local -a args=()
      [[ -z "$options" ]] || args+=(--single-select-options "$options")
      gh project field-create "$number" --owner "$owner" --name "$name" --data-type "$type" "${args[@]}" >/dev/null ||
        die "Не удалось создать поле $name."
    else
      jq -e --arg type "$type" '.dataType==$type' <<<"$field" >/dev/null || die "Проверь тип поля $name."
      missing=$(jq -c --arg options "$options" '
        ($options | split(",")) - [.options[]?.name]' <<<"$field") || exit 1
      if [[ "$missing" != '[]' ]]; then
        jq --argjson missing "$missing" '{
          query: "mutation($input: UpdateProjectV2FieldInput!) { updateProjectV2Field(input: $input) { clientMutationId } }",
          variables: {input: {fieldId:.id, singleSelectOptions:
            ([.options[] | {id,name,color,description}] + [$missing[] | {name:.,color:"GRAY",description:""}])}}
        }' <<<"$field" >"$1/options" || exit 1
        gh api graphql --input "$1/options" >/dev/null || die "Не удалось добавить варианты поля $name."
      fi
    fi
  done <<<"$spec"
  if ! jq -e --arg slug "$slug" 'any(.repositories.nodes[]; .nameWithOwner==$slug)' <<<"$project_data" >/dev/null; then
    gh project link "$number" --owner "$owner" --repo "$slug" >/dev/null || die 'Не удалось связать Project с репозиторием.'
  fi
  project_data=$(initializer_project_data "$id") || die 'Не удалось повторно прочитать поля GitHub Project.'
  jq -e --arg slug "$slug" 'any(.repositories.nodes[]; .nameWithOwner==$slug)' <<<"$project_data" >/dev/null ||
    die 'GitHub не подтвердил привязку Project к репозиторию.'
  fields=$(jq -e '.fields.nodes | arrays' <<<"$project_data") || exit 1
  tmp=$(mktemp "$file.XXXXXX") || exit 1
  trap 'rm -f -- "$tmp"' EXIT
  jq -e --arg repo "$repo" --arg owner "$owner" --argjson project "$meta" --argjson fields "$fields" '
    .fields as $required |
    ($fields | map(select(.name | strings | in($required)) |
      {key:.name,value:({id} + if has("options") then {options:(.options | map({key:.name,value:.id}) | from_entries)} else {} end)})
      | from_entries) as $actual |
    select(all($required | to_entries[]; . as $entry | ($actual[$entry.key].id | type)=="string" and
      all(($entry.value.options // {} | keys[]); ($actual[$entry.key].options[.] | type)=="string"))) |
    ($project | {number,id,url}) + {owner:$owner,repo:$repo,fields:$actual}
  ' .github/project.json.example >"$tmp" || die 'GitHub Project не прошёл проверку полей.'
  mv "$tmp" "$file" || exit 1
)
