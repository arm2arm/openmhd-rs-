# Orszag–Tang vortex in three dimensions

**OpenMHD-RS · C03 Drift · fixed periodic 64³ mesh**

The movie shows one synchronized ideal-MHD run in a unit cube, with γ = 5/3 and μ₀ = 1 in code units. The 3840 × 2160 master and 1920 × 1080 preview each run for 20 seconds at 24 fps. The poster shows the saved state at t ≈ 0.8333.

## Reading the film

The 13 timeline dots mark native states from t = 0 to 1 at approximately 1/12 intervals. Each dot gets a brief hold. **Interpolated** frames blend cell density and all three B components linearly in the displayed physical time, then retrace the lines and recalculate the current. Time eases between holds. Fast changes and intermediate sheet strengths are uncertain at this cadence. The initial density is uniform and the initial current lies below the display threshold.

- **Cyan** arrows point along B. RK4 traces the trilinear periodic field in both directions from 56 fixed Halton seeds, splitting each line at box crossings. Each frame shows instantaneous field direction.
- **Amber** shows |∇ × B| above 11 in field per box-length units. The renderer uses periodic centered differences with h = 1/64 and ray marches the trilinear magnitude. Opacity increases through 20. Shading also depends on depth and orientation.
- **Violet** shows gas density at z = 0.5, averaging the two adjacent cell layers. The linear color scale saturates at 0.5. Positive x points right and positive y up in this panel. The cube rotates independently.

## Source and verification

[Drift recovery record](https://github.com/arm2arm/openmhd-rs-/blob/e998189340c6534dfc82b909d95536c7db126f2c/benchmarks/m2/c03/RECOVERY.md) · [Run receipt](https://github.com/arm2arm/openmhd-rs-/blob/e998189340c6534dfc82b909d95536c7db126f2c/tests/reference/m2_c03_recovery/bdeda42e1f/outcome.json)

Source `bdeda42e1fe3b927bb801c13f9463e585b6014a8`, fixture `periodic-orszag-tang-v1`, profile `--cartesian-drift-hlld-v1`. All 13 checkpoint hashes, their parent chain, timestamps, executable and initial/final payload hashes match the archived evidence. Step 6144 at t = 0.999999999999909 was omitted in favor of step 6145 at exactly 1. No control, projected grid or Athena++ fields are included.

Coordinates and IDs establish x-fastest storage, then y and z. Density is mass divided by cell volume. The binary64 reduction recovers B from centroid A using the solver’s shared quadratic face averages on two face rings with inverse-distance weights and zero mean field. It matches the exported initial and final B to within 2.9 × 10⁻¹⁵ per component. The final standard deviation of Bz is 0.05316. The renderer uses float32 fields. At all snapshots and interval midpoints an independent curl check differed by at most 6.8 × 10⁻⁶ and the signed streamline tangent cosine exceeded 0.997. Both movies passed full FFmpeg and macOS AVFoundation decodes, with 480 ordered frames, H.264 yuv420p, fast start and no audio.

## Reproduce locally

Use the tools in this folder from the OpenMHD-RS repository root on Apple Silicon with Metal, Apple command line tools, Avenir Next, Menlo, uv and FFmpeg with libx264. With authorized REANA access, download only the existing archive. Skip the download if the cache is present. The commands submit no jobs.

```bash
mkdir -p results/film/input
reana-client download -w 29d3aa3c-fb40-4e5b-970c-b8275ca2b85a \
  -o "$PWD/results/film/input" run.json initial.gz checkpoint-{0..12}.bin trace.gz
uv venv --python 3.11 results/film/venv
source results/film/venv/bin/activate
uv pip install numpy==2.4.6 scipy==1.17.1 pillow==13.0.0
python scripts/films/orszag_tang_vortex/reduce.py
clang++ -O3 -std=c++20 -fobjc-arc -dynamiclib -framework Metal -framework Foundation \
  scripts/films/orszag_tang_vortex/render.mm -o results/film/render.dylib
python -B scripts/films/orszag_tang_vortex/audit.py
bash scripts/films/orszag_tang_vortex/encode.sh results/film/replay
swift scripts/films/orszag_tang_vortex/playback.swift results/film/replay/Orszag-Tang-*.mp4
```

The included records list all timestamps, source and media SHA-256 hashes and direction checks. GPU, font and encoder versions may affect output bytes. The original encode used FFmpeg 8.1.2.
