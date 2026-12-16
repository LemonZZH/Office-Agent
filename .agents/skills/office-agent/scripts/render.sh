#!/usr/bin/env bash
# render.sh — PPTX → PDF → 逐页 PNG（供视觉验收）
# 用法: render.sh <deck.pptx> [输出目录]   默认输出到 pptx 同级 render/
#
# PPT_FONT_DIR 可指定额外字体目录；macOS 默认从系统字体建立本次用户配置的链接。
# 不修改用户桌面应用或 bundled runtime，也不在 PPTX 内嵌/分发字体文件。
set -euo pipefail

if [ "$#" -lt 1 ]; then
  echo "usage: render.sh <deck.pptx> [output directory]" >&2
  exit 2
fi
PPTX="$1"
[ -f "$PPTX" ] || { echo "not found: $PPTX" >&2; exit 1; }
OUT="${2:-$(dirname "$PPTX")/render}"
mkdir -p "$OUT"
STEM="$(basename "${PPTX%.pptx}")"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

FONT_DIR="${PPT_FONT_DIR:-}"
if [ -z "$FONT_DIR" ] && [ "$(uname -s)" = Darwin ]; then
  FONT_DIR=/System/Library/Fonts
fi
if [ -n "$FONT_DIR" ]; then
  [ -d "$FONT_DIR" ] || { echo "font directory not found: $FONT_DIR" >&2; exit 1; }
  FONT_DIR="$(cd "$FONT_DIR" && pwd)"
  mkdir -p "$WORK/profile/user/fonts"
  for FONT in "$FONT_DIR"/*.{ttf,ttc,otf} "$FONT_DIR"/Supplemental/*.{ttf,ttc,otf}; do
    [ -f "$FONT" ] || continue
    ln -sf "$FONT" "$WORK/profile/user/fonts/$(basename "$FONT")"
  done
fi

SOFFICE="$(command -v soffice || echo /Applications/LibreOffice.app/Contents/MacOS/soffice)"
# Isolate the profile from open desktop windows and concurrent renders.
"$SOFFICE" "-env:UserInstallation=file://$WORK/profile" --headless --convert-to pdf --outdir "$WORK" "$PPTX" >/dev/null
[ -s "$WORK/$STEM.pdf" ] || { echo "PDF conversion failed: $PPTX" >&2; exit 1; }
pdftoppm -png -r 150 "$WORK/$STEM.pdf" "$WORK/slide"
# Publish only after conversion succeeds; remove stale pages from an older, longer deck.
rm -f "$OUT"/slide-*.png
cp "$WORK/$STEM.pdf" "$OUT/$STEM.pdf"
cp "$WORK"/slide-*.png "$OUT/"
echo "rendered: $OUT/slide-*.png"
