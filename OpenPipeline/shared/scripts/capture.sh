#!/usr/bin/env bash
# Capture a screenshot, video, trace or GIF for visual proof.
# Dependencies are optional: the script prints one line and stops when missing.
set -euo pipefail

MODE="shot"
URL=""
OUT=""
INPUT=""
WAIT=700
FULL_PAGE=0
FPS=10
WIDTH=960

usage() {
  cat <<'EOF'
OpenPipeline/shared/scripts/capture.sh --mode shot|video|trace|gif --out FILE [options]

  --url URL        страница для shot/video/trace
  --out FILE       куда сохранить артефакт
  --wait MS        пауза после загрузки (по умолчанию 700)
  --full-page      скриншот всей страницы
  --input FILE     видео для --mode gif
  --fps N          кадры в секунду для gif (по умолчанию 10)
  --width N        ширина gif (по умолчанию 960)

Зависимости: Node.js + playwright для браузера, ffmpeg для gif.
Артефакты не коммитятся; путь по умолчанию — ${TMPDIR:-/tmp}/{{TEMP_SLUG}}/proof.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --mode) MODE="$2"; shift 2 ;;
    --url) URL="$2"; shift 2 ;;
    --out) OUT="$2"; shift 2 ;;
    --input) INPUT="$2"; shift 2 ;;
    --wait) WAIT="$2"; shift 2 ;;
    --full-page) FULL_PAGE=1; shift ;;
    --fps) FPS="$2"; shift 2 ;;
    --width) WIDTH="$2"; shift 2 ;;
    --help|-h) usage; exit 0 ;;
    *) printf 'capture: неизвестный флаг %s\n' "$1" >&2; exit 2 ;;
  esac
done

[[ -n "$OUT" ]] || { printf 'capture: нужен --out FILE\n' >&2; exit 2; }
mkdir -p "$(dirname "$OUT")"

if [[ "$MODE" == "gif" ]]; then
  command -v ffmpeg >/dev/null 2>&1 || {
    printf 'capture: для gif нужен ffmpeg (brew install ffmpeg / apt install ffmpeg)\n'
    exit 1
  }
  [[ -n "$INPUT" && -f "$INPUT" ]] || { printf 'capture: для gif нужен --input FILE\n' >&2; exit 2; }
  ffmpeg -y -loglevel error -i "$INPUT" \
    -vf "fps=$FPS,scale=$WIDTH:-1:flags=lanczos" "$OUT"
  printf 'capture: %s\n' "$OUT"
  exit 0
fi

[[ -n "$URL" ]] || { printf 'capture: нужен --url URL\n' >&2; exit 2; }

if ! command -v node >/dev/null 2>&1 || ! node -e "require('playwright')" >/dev/null 2>&1; then
  if [[ "$MODE" == "shot" ]] && command -v npx >/dev/null 2>&1; then
    npx --yes playwright screenshot --wait-for-timeout="$WAIT" \
      ${FULL_PAGE:+--full-page} "$URL" "$OUT"
    printf 'capture: %s\n' "$OUT"
    exit 0
  fi
  printf 'capture: нужен Node.js и playwright (npm i -D playwright && npx playwright install chromium)\n'
  exit 1
fi

MODE="$MODE" URL="$URL" OUT="$OUT" WAIT="$WAIT" FULL_PAGE="$FULL_PAGE" node - <<'JS'
const { chromium } = require('playwright');
const path = require('path');
const fs = require('fs');

(async () => {
  const mode = process.env.MODE;
  const url = process.env.URL;
  const out = process.env.OUT;
  const wait = Number(process.env.WAIT || 700);
  const fullPage = process.env.FULL_PAGE === '1';
  const browser = await chromium.launch();
  const context = await browser.newContext(
    mode === 'video' ? { recordVideo: { dir: path.dirname(out) } } : {}
  );
  if (mode === 'trace') await context.tracing.start({ screenshots: true, snapshots: true });
  const page = await context.newPage();
  await page.goto(url, { waitUntil: 'networkidle' });
  await page.waitForTimeout(wait);
  if (mode === 'shot') {
    await page.screenshot({ path: out, fullPage });
  } else if (mode === 'trace') {
    await context.tracing.stop({ path: out });
  } else if (mode === 'video') {
    const video = page.video();
    await context.close();
    await browser.close();
    const from = await video.path();
    fs.renameSync(from, out);
    console.log('capture: ' + out);
    return;
  }
  await browser.close();
  console.log('capture: ' + out);
})().catch((error) => {
  console.error('capture: ' + error.message);
  process.exit(1);
});
JS
