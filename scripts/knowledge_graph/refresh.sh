#!/usr/bin/env bash
# Regenerate the knowledge graph, development timeline, animation and interactive
# page from committed history. Run on request only (owner decision, 2026-11-30).
#
#   scripts/knowledge_graph/refresh.sh [git-ref]      default: origin/main
#
# Reads git objects only; writes docs/images/knowledge_graph/ and
# docs/data/knowledge_graph/. Needs python3 with matplotlib and numpy, and ffmpeg.
# Set KG_SVG=1 to also write SVG figures.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(git -C "$HERE" rev-parse --show-toplevel)"
REF="${1:-origin/main}"
SHA="$(git -C "$ROOT" rev-parse --verify "${REF}^{commit}")"
IMG="$ROOT/docs/images/knowledge_graph"
DATA="$ROOT/docs/data/knowledge_graph"
command -v ffmpeg >/dev/null || { echo "ffmpeg is required for the animation" >&2; exit 1; }
mkdir -p "$IMG" "$DATA"
FRAMES="$(mktemp -d)"
trap 'rm -rf "$FRAMES"' EXIT
cd "$HERE"

echo "Extracting citations and history at $REF ($SHA)"
python3 extract.py "$ROOT" "$SHA" "$DATA/data.json"
python3 plot_graph.py "$DATA/data.json" "$IMG"
python3 plot_timeline.py "$DATA/data.json" "$IMG"
python3 plot_compute.py "$DATA/compute_hours.csv" "$IMG"
python3 plot_tokens.py "$DATA/token_usage.csv" "$IMG"
python3 animate.py "$DATA/data.json" "$FRAMES"
ffmpeg -loglevel error -y -framerate 10 -i "$FRAMES/f%04d.png" -c:v libx264 -pix_fmt yuv420p -crf 22 \
  -preset slow -movflags +faststart "$IMG/knowledge_graph_evolution.mp4"
ffmpeg -loglevel error -y -framerate 10 -i "$FRAMES/f%04d.png" \
  -vf "scale=1024:-1:flags=lanczos,palettegen=max_colors=160:stats_mode=full" "$FRAMES/palette.png"
ffmpeg -loglevel error -y -framerate 10 -i "$FRAMES/f%04d.png" -i "$FRAMES/palette.png" \
  -lavfi "scale=1024:-1:flags=lanczos [x]; [x][1:v] paletteuse=dither=none:diff_mode=rectangle" \
  "$IMG/knowledge_graph_evolution.gif"
python3 build_page.py "$DATA/data.json" template.html "$IMG/index.html" --standalone

echo
echo "Refreshed from $REF ($SHA)."
echo "Before committing: add any 'uncatalogued identifier' above to catalog.py and rerun,"
echo "add new milestones to viz_common.EVENTS, update component statuses in extract.py,"
echo "extend compute_hours.csv and token_usage.csv (see docs/KNOWLEDGE_GRAPH.md),"
echo "and update the numbers quoted in docs/KNOWLEDGE_GRAPH.md."
