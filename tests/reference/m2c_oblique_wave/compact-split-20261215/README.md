# Compact quadratic curl through the first moving interval

15 December 2026 UTC · [Registration](../../../../benchmarks/m2/alfven/COMPACT_SPLIT.md) · [Paired cases](summary.json) · [Arithmetic-face replay](arithmetic-face.json)

**Retain as an experiment.** On this 8³ oblique wave the compact
method reduces the magnetic L1 error by at least 81.20% in every pair.
All 36 raw divergence comparisons worsen. The trial covers the first
1/32,768 of a period. It cannot establish full-period accuracy or
qualify the method for production. The original B01 series is unchanged.

## Measurements

Both methods use the projected opening with the same resolved limiters.
Only the quadratic curl support changes, from four cell widths to 2.5.
The new radius applies to the opening, its transpose and normal
diagonal, the tangent of the moving stencil and the screened corrections
at both stages. The cleaning equation and parameters are held fixed.
All comparisons use a periodic unit cube, 512 generators, binary64,
γ = 5/3, unit permeability, field perturbation amplitude 0.1 and
wavevector (1, 2, 3) in cycles per box. Every trajectory used the same
nominal cap T/128 and level 8 event schedule. The last tick was 4,096.

| Diagnostic | Four widths | 2.5 widths |
| --- | ---: | ---: |
| Opening magnetic L1 / amplitude | 0.688078738 | 0.129291788 |
| Standing, after one step | 0.688078629 | 0.129310097 |
| Travelling, after one step | 0.688078737 | 0.129313455 |
| Largest final linear cell-fit divergence RMS | 2.04554e−5 | 0.0872569 |
| Largest final arithmetic-face divergence RMS | 2.04555e−5 | 0.0872571 |
| Largest final limited-face divergence RMS | 2.10337e−5 | 0.0949118 |

The three [discrete divergences](../../../../crates/mhd-vector-pot/src/operators3.rs)
are the trace of an independent linear least-squares field fit and
two finite-volume flux sums, using the arithmetic mean or the mean
of limited linear reconstructions at each face. These are unscaled
volume-weighted RMS values in code units. The limited-face diagnostic
depends on frame even when the fields agree. Compact standing endpoints
range from 0.094435 to 0.094911.

The [independent replay](../../../../benchmarks/m2/alfven/compact_divergence.py)
reconstructs the arithmetic-face diagnostic D from the saved oriented
polygon vertices for 12,288 cell samples. The maximum cell discrepancy
was 6.31e−15 or less. On the opening mesh the analytic cell averages
alone gave RMS 0.225183. The RMS of D applied to the difference between
computed and analytic fields fell from 0.225203 to 0.137930. With the
wider stencil these two terms nearly cancel. The saved cross terms
explain why the raw diagnostic and field accuracy move in opposite
directions. This analysis leaves every raw divergence criterion in place.

## Checks and reproducibility

- Rust source `1530b306e4c3e7509d749113070abf39bc2bbb14` and Rust 1.85.1.
  nnewl2 job 4108 passed 193 library and 31 targeted release tests.
  Smooth continuation and translated checkpoint restoration passed.
  Retagging the translated restart with the old width failed its witness.
  REANA workspace `5134ac6c-f7c9-41cc-ac6c-ec9260a10002` passed formatting,
  strict Clippy and 970 tests. Ten separate release geometry cases passed.
- Native jobs 4109–4120 and independent reviews 4122–4133 used
  reader `ed5f2a2f9e2aa808900102f8c96b42706b434df1` after reader controls
  in 4121. Job 4134 checked all 87,534,080 native bytes via their
  per-case hashes. All six four-width runs exactly matched the
  [previous streams](../split-projection-20261215/summary.json).
  Both opening predictions matched all 6,144 cells to 1.055e−14 or
  better in potential, magnetic and target components.
- Gas and geometry matched at the opening. The largest scaled gas
  drift was 1.24e−19 or less and the measured harmonic drift was zero.
  Lowest density and pressure were 0.9999956 and 0.0948336.
  The largest normalized boost difference was below 7.91e−14.
- Job 4135 reproduced both complete summaries on two Python versions.
  Job 4136 reran the second boosted travelling compact case from the
  driver and reproduced all 7,320,485 bytes. Job 4147 reproduced the
  separate polygon analysis byte for byte with both interpreters.

## Reproduction

Run from the repository root with the locked Rust toolchain. The reader
needs Python 3 and the project geometry modules. Install SciPy for the
faster candidate geometry search. The final clipping checks remain exact.
Use a fresh output directory and identify the revision of the actual
executable. The archived driver was built from the Rust source above.

```sh
cargo build --locked --release --features rounded-unit-periodic-chart,portable-wave \
  -p mhd-vector-pot --example m2c-alfven
export PYTHONPATH="$PWD/scripts:$PWD/benchmarks/m2/events"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
d=benchmarks/m2/alfven
python3 -B "$d/test_split_boost_step.py"
python3 -B "$d/test_split_projection.py"
python3 -B "$d/test_split_projection_archive.py"
python3 -B "$d/test_compact_split.py"
python3 -B "$d/test_compact_split_archive.py"
python3 -B "$d/test_compact_divergence.py"
```

Submit each combination of `arm` (projected, compact), `wave` (standing,
travelling) and `boost` (0, 1, 2) separately. Each job needs four CPUs and
16 GiB. Set `out` to a shared empty directory with a `reviews` subdirectory.
Use a 20-minute limit per native step and the same limit for its replay.

```sh
key="$arm-$wave-$boost"
python3 -B "$d/run_split_projection.py" target/release/examples/m2c-alfven \
  "$(git rev-parse HEAD)" "slurm/$SLURM_JOB_ID" "$out" "$arm" "$wave" "$boost"
python3 -B "$d/compact_split.py" case "$out/$key" "$out/reviews/$key.json"
```

After all twelve reviews succeed, run the comparison once.

```sh
python3 -B "$d/compact_split.py" join "$out/reviews" "$out/summary.json"
python3 -B "$d/compact_divergence.py" "$out" "$out/arithmetic-face.json" --workers 4
```
