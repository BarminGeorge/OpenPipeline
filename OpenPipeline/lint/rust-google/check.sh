#!/usr/bin/env bash
set -euo pipefail

formatter=nightly-2026-12-27
if [[ "${CI:-}" == true ]]; then
  rustup toolchain install "$formatter" --profile minimal --component rustfmt --no-self-update
  rustup component add clippy
fi
cargo "+$formatter" fmt --all -- --check
cargo clippy --workspace --all-targets
