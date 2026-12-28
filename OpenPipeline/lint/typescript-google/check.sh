#!/usr/bin/env bash
set -euo pipefail

if [[ "${CI:-}" == true ]]; then npm ci --include=dev; fi
npm run lint:style
