# Mixed timesteps on stationary generators

20 December 2026 UTC · [M4](../../../../docs/ROADMAP.md) · [#15](https://github.com/arm2arm/openmhd-rs-/issues/15)

The previous mixed-clock solver reconstructed identical endpoint geometry
on all 64 ticks. In six paired measurements, retaining that geometry
reduced elapsed time by a median factor of **4.23**. The resulting mixed
and equal clocks took about the same time. All 18 output traces matched
their own [earlier controls](https://github.com/arm2arm/openmhd-rs-/blob/6cb03b518728848b96621efff0ef5bca4ce1bc76/tests/reference/m4_adaptation/a90db3a17b/times.json.gz)
byte for byte, including the failures of the independent magnetic
divergence checks. A speed advantage over equal clocks at a specified
accuracy remains unproven.

## What changes

Reuse the live geometry and its fitted operators only on the single-process
dense path with zero generator velocities, unchanged IDs, identical periodic
windings and bit-identical coordinates. Check the original stencil. A tiny
velocity still disqualifies reuse even if the coordinates round back to
their old values. Indexed and distributed drifts retain their rebuilds.
Each tick still integrates its oriented areas, Heun sweeps and volume
changes, reconstructs the evolving state and updates pending fluxes.

The Rust tests compare each tick and native checkpoint on regular and
irregular meshes against the rebuilding path with a simulated two-rank
layout. They resume from a checkpoint with pending flux. This timing
experiment measures one process with eight Rayon workers. Deforming
meshes, MPI communication and gravity are outside its scope.

## Measurement

Use the [crossed-field setup](https://github.com/arm2arm/openmhd-rs-/blob/6cb03b518728848b96621efff0ef5bca4ce1bc76/benchmarks/m4/adaptation/volume/work/flux/refine/fluid/cadence/motion/crossed/TIME.md)
with four subdivisions. The periodic unit cube has 32³ fixed gas cells,
512 passive particles, mean field (0.25, 0, 0), ideal gas γ = 5/3,
binary64 code units, no expansion and no gravity. Evolve 16 intervals
of 1/2048 to 1/128. The fast cap is 1/4096. Mixed clocks alternate
fast and slow cells at 2:1, with four active ticks per interval. Equal
fast clocks use two ticks per interval.

- **A** uses the original solver with mixed clocks.
- **B** uses the updated solver with mixed clocks.
- **C** uses the updated solver with equal fast clocks.

Run each permutation once, sequentially within a single eight-core Slurm
allocation. The six allocations could run concurrently. Measure from
immediately before launching the job step to its return, including
startup, evolution, profiling and trace writes. Exclude queueing, builds,
checksums and comparison. The last two columns are ratios within each
allocation. Take the median of each column independently.

| Order | A (s) | B (s) | C (s) | A/B | B/C |
| --- | ---: | ---: | ---: | ---: | ---: |
| ABC | 323.644 | 69.899 | 70.128 | 4.630 | 0.997 |
| ACB | 324.506 | 69.961 | 69.885 | 4.638 | 1.001 |
| BAC | 287.667 | 71.290 | 67.901 | 4.035 | 1.050 |
| BCA | 247.621 | 59.707 | 59.768 | 4.147 | 0.999 |
| CAB | 287.956 | 66.684 | 69.703 | 4.318 | 0.957 |
| CBA | 248.922 | 61.636 | 58.996 | 4.039 | 1.045 |
| Median | 287.812 | 68.291 | 68.802 | 4.233 | 1.000 |

The median sum of the geometry timers fell from 230.98 s to 18.78 s.
This interval includes tessellation, operator preparation and geometric
conservation work. Tessellation alone occupied a median of 12.51 s in A.
The previous path reported 2,097,152 quadratic and as many linear fit
rows over its 64 rebuilds. B prepared zero new rows during the drifts.
Initial fits still exist. The synchronized path in C exposes only total
advance times. Its zero detail counters indicate missing instrumentation.
Each order has a single observation, with shared machine load uncontrolled.

## Reproduce

From the repository root, run `python3 -B benchmarks/m4/moving-bins/stationary/summary.py`
to verify the [compressed record](../../../../tests/reference/m4_stationary_drift/fa6fc9188f/profiles.json.gz)
and print the table. The record contains build and trace digests,
nanosecond times relative to the first step of each allocation and
all 960 tick records. The regression test also rejects incomplete orders,
overlapping runs, changed reference digests and inconsistent counters.
The archive supports replay of these measurements. Regenerate the full
traces to check the solver output independently.

The two solver commits are `21351b815ee48be34ebe832fe1a7eb8f5095e152`
and `fa6fc9188f1fa65fc4c5bd5683a40e6bc23f945e`. Both timing builds used
the same example from [#313](https://github.com/arm2arm/openmhd-rs-/pull/313).
With all three commits available, set `solver` to each revision in turn
and start from a separate fresh directory for each build. These commands
run from the repository root. They leave the source checkout unchanged.

```bash
set -euo pipefail
driver=6cb03b518728848b96621efff0ef5bca4ce1bc76
tree=$(git merge-tree --write-tree "$solver" "$driver")
test "$(git rev-parse "$tree:crates/mhd-vector-pot")" = "$(git rev-parse "$solver:crates/mhd-vector-pot")"
work=$(mktemp -d)
git archive "$tree" | tar -xf - -C "$work"
source_file="$work/crates/mhd-vector-pot/src/moving3/local_steps/moving.rs"
python3 -B benchmarks/m4/moving-bins/stationary/instrument.py <"$source_file" >"$work/profiled.rs"
mv "$work/profiled.rs" "$source_file"
cargo +1.85.1 build --release --locked --manifest-path "$work/Cargo.toml" -p cosmology --example adaptive-gravity
```

The [filter](instrument.py) checks that the instrumented Rust file
matches the recorded digest. The patch digest in the archive identifies
the original build wrapper. Both builds used Rust 1.85.1 with Open MPI
5.0.10 installed. The production library includes no extra timing output.
Set `binary` to the corresponding release example, `mode` to `mixed`
for A and B or `fast` for C, and use a unique output directory per run.

```bash
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=8
srun --exact --ntasks=1 --cpus-per-task=8 --cpu-bind=cores --kill-on-bad-exit=1 \
    "$binary" induction-grid-sub4 32 fixed "$mode" off 8 >trace 2>phases
sha256sum trace
```
