#!/usr/bin/env bash
# Run an agent command in a container with only the repository mounted.
# No $HOME, .ssh, .env or host environment is passed through.
set -euo pipefail

IMAGE="${SANDBOX_IMAGE:-openpipeline-sandbox}"
REBUILD=0
CHECK=0

usage() {
  cat <<'EOF'
OpenPipeline/sandbox/run.sh [--check] [--rebuild] [--image NAME] [-- command...]

  --check    напечатать, доступен ли docker, и выйти
  --rebuild  пересобрать образ
  --image    имя образа (по умолчанию openpipeline-sandbox)

Без команды запускает bash внутри контейнера. Монтируется только корень
репозитория в /work; /tmp — tmpfs, корневая ФС только для чтения.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --check) CHECK=1; shift ;;
    --rebuild) REBUILD=1; shift ;;
    --image) IMAGE="$2"; shift 2 ;;
    --help|-h) usage; exit 0 ;;
    --) shift; break ;;
    *) break ;;
  esac
done

if ! command -v docker >/dev/null 2>&1; then
  printf 'docker: не найден — поставь Docker Desktop или Podman с docker-совместимым CLI\n'
  if [[ "$CHECK" == 1 ]]; then exit 0; fi
  printf 'sandbox: запуск без docker невозможен\n' >&2
  exit 1
fi

if [[ "$CHECK" == 1 ]]; then
  printf 'docker: ok %s\n' "$(docker --version 2>/dev/null || printf 'unknown')"
  exit 0
fi

ROOT=$(git rev-parse --show-toplevel 2>/dev/null) || {
  printf 'sandbox: запусти из git-репозитория\n' >&2
  exit 1
}

if [[ "$REBUILD" == 1 ]] || ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
  printf 'sandbox: собираю %s\n' "$IMAGE" >&2
  docker build -t "$IMAGE" -f "$ROOT/OpenPipeline/sandbox/Dockerfile" "$ROOT/OpenPipeline/sandbox"
fi

# GH_TOKEN is the only host variable passed through. Git and gh use it inside.
docker run --rm -it \
  --read-only \
  --tmpfs /tmp:rw,exec,size=512m \
  --network bridge \
  -v "$ROOT:/work:rw" \
  -w /work \
  -e GH_TOKEN="${GH_TOKEN:-}" \
  -e GIT_AUTHOR_NAME="${GIT_AUTHOR_NAME:-agent}" \
  -e GIT_AUTHOR_EMAIL="${GIT_AUTHOR_EMAIL:-agent@localhost}" \
  -e GIT_COMMITTER_NAME="${GIT_COMMITTER_NAME:-agent}" \
  -e GIT_COMMITTER_EMAIL="${GIT_COMMITTER_EMAIL:-agent@localhost}" \
  -u agent \
  "$IMAGE" \
  ${1:+"$@"}
