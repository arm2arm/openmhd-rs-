# Projected opening on the deforming B01 mesh

The [registered one-step comparison](../../../../benchmarks/m2/alfven/PROJECTED_SPLIT.md)
passed for both waves and all three reference frames. It reduced the
magnetic error by only **0.648% relative**. This leaves 68.81% of the
perturbation amplitude in error on this coarse mesh. The screened
initialization stays opt-in. The original long-running trajectories,
defaults and checkpoint formats are unchanged.

The entries below are volume-weighted vector L1 errors divided by the
wave amplitude 0.1. All three frames agree to the digits shown. Both
arms advanced from zero to $T/32768$ on an identical event schedule.
The unsaturated CFL estimates differ between arms. The cap, actual
first tick 4096 of 1048576, interval and all face witnesses match.

| State | Original | Projected |
| --- | ---: | ---: |
| Both openings | 0.692567475361 | 0.688078738057 |
| Standing after one interval | 0.692566783430 | 0.688078629337 |
| Travelling after one interval | 0.692567441140 | 0.688078737284 |

The raw divergence measures are volume-weighted RMS in code units.
Each column takes the maximum over both waves and three boosts.
These diagnostics differ from the magnetic field error.

| Independent operator | Original opening | Projected opening | Original end | Projected end |
| --- | ---: | ---: | ---: | ---: |
| Cell least squares | 1.69240e−3 | 2.04558e−5 | 1.69237e−3 | 2.04554e−5 |
| Limited face | 1.89492e−3 | 2.18186e−5 | 1.82175e−3 | 2.10337e−5 |
| Mean face | 1.69240e−3 | 2.04558e−5 | 1.69238e−3 | 2.04555e−5 |

**Correction, 20 December 2026.** The original table interchanged the
two face labels. The [signed opening replay](../opening-divergence-20261220/README.md)
confirmed the native order of cell least squares, mean face and limited
face. All values and the [original JSON](summary.json) are unchanged.

All 12 traces had positive pressure and density. The largest normalized
gas drift was below 1.233e−19. The measured mean-field drift rounded to
zero. Comparing the moving frames with rest gave a maximum normalized
state L1 of 7.902e−14 and magnetic L1 below 4.127e−16 of the amplitude.
The two arms shared the exact initial conserved integrals and both
endpoint geometries. Pressure is recovered from the stored total
energy and discrete field and can therefore change with initialization.

## Evidence and scope

The [summary](summary.json) retains the byte counts, native stream
digests, common geometry and cell digests, diagnostics and comparisons.
The cluster retains the 87,534,080 raw bytes. CI checks the compact
archive and damaged inputs. To repeat the physical audit, regenerate the
native traces with the commands below.

- Registration `03264c574f5b7f5525ccb8c3b9757fa1fc25d508`.
- Rust source `0b5f630e7589ea88421a1cde7909000b3ebf71c8` with Rust 1.85.1.
  Slurm 3970 passed 8 material, 14 oblique-wave and 192 library tests.
  REANA passed formatting, strict Clippy and 966 workspace tests.
  The ten opt-in motion tests passed in separate release workflows.
- Slurm 3971–3982 executed the twelve independent native jobs.
  Reader `81032206a8ab205b11ff027f16f4a5cdb4d7d365` passed the controls under two
  interpreters in 3983. Jobs 3984–3995 reconstructed each polyhedron,
  analytic mean, gas budget and face exchange. Job 3996 compared the
  full matrix. Native solver SHA-256 and individual run IDs are in the summary.
- This is a first-step check. It cannot establish full-period accuracy,
  spatial convergence, continued restart equivalence or C02 acceptance.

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
```

Submit each combination of `arm` (original, projected), `wave` (standing,
travelling) and `boost` (0, 1, 2) separately. Each job needs four CPUs and
16 GiB. Set `out` to a shared empty directory with a `reviews` subdirectory.
Use a 20-minute limit per native step and the same limit for its replay.

```sh
key="$arm-$wave-$boost"
python3 -B "$d/run_split_projection.py" target/release/examples/m2c-alfven \
  "$(git rev-parse HEAD)" "slurm/$SLURM_JOB_ID" "$out" "$arm" "$wave" "$boost"
python3 -B "$d/split_projection.py" case "$out/$key" "$out/reviews/$key.json"
```

After all twelve reviews succeed, run the comparison once.

```sh
python3 -B "$d/split_projection.py" join "$out/reviews" "$out/summary.json"
```
