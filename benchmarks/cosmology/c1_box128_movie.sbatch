#!/bin/bash
set -euo pipefail
cd "$1"
source_dir=${2:-.}
output=${3:-movie}
(cd "$source_dir"; sha256sum --strict -c movie-inputs.sha256)
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export PYTHONNOUSERSITE=1
work=$(mktemp -d "${SLURM_TMPDIR:-/tmp}/c1-box128-movie.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkdir "$work/python" "$work/bin" "$work/mpl"
for wheel in movie-wheels/*.whl; do
    python3 -m zipfile -e "$wheel" "$work/python"
done
encoders=("$work"/python/imageio_ffmpeg/binaries/ffmpeg-*)
test "${#encoders[@]}" = 1
test -f "${encoders[0]}"
chmod u+x "${encoders[0]}"
ln -s "${encoders[0]}" "$work/bin/ffmpeg"
export PATH="$work/bin:$PATH" PYTHONPATH="$work/python:$PWD" MPLCONFIGDIR="$work/mpl"
ffmpeg -version
python3 -B "$source_dir/render_box128_log16.py" "$PWD" "$PWD/$output"
ffmpeg -nostdin -v error -i "$output/cosmic-web-128.mp4" -f null -
sha256sum "$output"/{cosmic-web-128.mp4,cosmic-web-z0.png,snapshots.csv,media.json} > "$output.sha256.partial"
mv "$output.sha256.partial" "$output.sha256"
