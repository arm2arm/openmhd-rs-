# Local linear fits on a moving mesh

14 December 2026 UTC · [Plan](PLAN.md) · [Measurements and hashes](../../../../../../tests/reference/m3_moving_owners/7d8078f824/checks.json) · [Quadratic fits](../fits/README.md)

**Two MPI ranks with eight workers each were fastest on the 16³ wave.**
On 16 cores across two nodes, they advanced the 16 ticks in 14.94 s.
The largest saving was on 16 single-worker ranks. Building 85.7% fewer
linear fit pairs between synchronizations reduced median advance time
by 7.0%. The 64-cell irregular control ran slightly slower. These
short comparisons leave the geometry catalogue and synchronized state
replicated.

![Median advance time and fraction of linear fit pairs avoided for four MPI layouts](linear.png)

## Paired timings

Both modes use the same local quadratic fits. In `--fits` every rank
also builds both linear fits for every cell. In `--linear` it builds
them only for cells it owns or needs to solve a face. Each row comes
from three pairs on the same cores, alternating the first mode.
Advance is the largest per-rank sum across 16 ticks. The table shows
medians with ranges, and sums fit pairs across ranks on the 12
intermediate ticks. All four synchronized ticks retain all fits.

| Ranks × workers | Full linear (s) | Local linear (s) | Time saved | Fit pairs built |
| --- | ---: | ---: | ---: | ---: |
| 2 × 8 | 15.04 (15.01–15.05) | 14.94 (14.94–14.97) | 0.6% | 98,304 → 61,338 |
| 4 × 4 | 15.42 (15.42–15.45) | 15.03 (14.97–15.09) | 2.5% | 196,608 → 75,342 |
| 8 × 2 | 18.53 (18.44–18.58) | 17.61 (17.60–17.64) | 4.9% | 393,216 → 95,142 |
| 16 × 1 | 26.40 (26.37–26.41) | 24.55 (24.54–24.56) | 7.0% | 786,432 → 112,836 |

Geometry uses the same maximum-rank convention as advance. Wall time
includes launch, initialization, diagnostics and output. RSS is the
highest per-rank peak over all trials. The aggregate advance payload
received by all ranks and the Peano–Hilbert cuts were identical
within each pair.

| Ranks × workers | Geometry (s) | Wall (s) | Peak RSS (MiB) | Advance payload (MiB) |
| --- | ---: | ---: | ---: | ---: |
| 2 × 8 | 6.74 → 6.65 | 21.64 → 21.59 | 571.42 → 564.70 | 931.5 |
| 4 × 4 | 8.78 → 8.39 | 22.30 → 21.90 | 562.34 → 553.01 | 1903.2 |
| 8 × 2 | 12.41 → 11.52 | 25.41 → 24.51 | 551.63 → 542.11 | 3017.3 |
| 16 × 1 | 19.09 → 17.22 | 33.77 → 31.77 | 459.32 → 447.42 | 4182.2 |

The four-rank 8³ wave control used two workers per rank. It built
10,794 intermediate fit pairs instead of 24,576 and advanced in
2.59 s versus 2.66 s. On the irregular Lloyd mesh the count fell
from 3,072 to 2,472 while advance took 33.91 s versus 33.87 s.
Both controls used one pair each. A separate two-rank run saved
the pending gas after tick two. Resuming on four ranks took 80.03 s
wall time including 27.63 s of advance. The last 14 ticks and
final checkpoint matched the uninterrupted serial run.

## What changed

[MovingSteps3::distribute_linear_fits](../../../../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/owned.rs)
enables the [compact fit storage](../../../../../../crates/mhd-vector-pot/src/moving3/stage/linear.rs)
on intermediate ticks already eligible for local quadratic fits. Each
selected real cell has a gradient and a face transport fit. A rank
can solve a face without owning either cell. The union of owners and
face endpoints therefore matters. The first ring of gas requests comes
directly from face incidence. Repeated periodic images keep their
original sample order. Wider gas stencils still request their full
support. Unsupported methods, including spectral solves and
low-dissipation point transport, keep the full operators. The
defaults and native checkpoint format are unchanged.

The [fixture and method](../fits/README.md#why-the-answer-can-stay-identical)
use binary64 in a periodic unit cube, an ideal gas with γ = 5/3,
unit magnetic permeability and no gravity. The prescribed wave
changes its fast cells and moves a cut in the third window. It runs
to 1/512 in code units. The irregular gas follows the flow with one
Lloyd correction capped at 0.1 times the sound speed, to 2⁻¹⁹. Neither
fixture validates arbitrary topology changes or a full wave period.

## Evidence and reproduction

* Job 2405 passed 943 workspace tests with 10 ignored on Rust 1.85.1.
  Job 2406 passed strict Clippy for the MPI library, tests and two
  examples on Rust 1.97.1 and Open MPI 5.0.10. Release tests passed
  for MPI (27), vector potential (186) and certified geometry (2).
* Jobs 2407–2408 tested direct and relayed exchanges on four ranks.
  The controls cover inconsistent modes, damaged fields, rows and
  columns, rollback and retry. Jobs 2409–2419 produced 33 native files.
  The [runner](linear_run.py) compared all rank traces and final files
  with serial and checked the pending checkpoint before restarting.
* Job 2421 reread all files, regenerated identical trace records and
  reductions, and passed ten [tests](test_linear.py). The
  [replay](replay_linear.py) verifies the archived clocks, physical
  traces, synchronized wave divergence records, workload, fit counts,
  placement, dependencies, message sizes and checkpoint digests.
  See the [scaling method](../README.md) for the diagnostic operators.
  Native files and private placement logs remain on the cluster.

From the repository root use Python 3.11 or newer. Only plotting
requires Matplotlib.

```sh
d=benchmarks/m4/moving-bins/owners/scaling/linear
python3 -B "$d/test_linear.py" -v
python3 -B "$d/replay_linear.py" > verified-linear.json
python3 -B "$d/plot_linear.py" verified-linear.png
```

For a new Slurm run follow the [parent build recipe](../README.md#run-another-matrix-on-slurm)
through stripping `driver`, with `rev=7d8078f8246a3dc81154bdf051dcb13de73d7bc9`.
Keep `d` pointing to the parent scaling directory. Run the workspace
and MPI build checks in separate allocations and retain both job IDs.
The [submitter](submit_linear.py) takes those IDs in that order.
Stage the runner files from `48cca4bfa9e3193ebf52078d9d40f23a3e0e7892` or the matching
files in this checkout. From the campaign directory run

```sh
strip -o faults target/release/examples/moving-face-faults
sha256sum driver faults > binary.sha256
cargo test --manifest-path source/Cargo.toml --release --locked --offline -p mhd-vector-pot --lib
cargo test --manifest-path source/Cargo.toml --release --locked --offline -p moving-mesh --lib oracle::certified
cp "$d/fits/fit_run.py" "$d/linear/linear_run.py" "$d/linear/submit_linear.py" "$d/linear/linear.sh" .
sha256sum run.py fit_run.py linear_run.py submit_linear.py linear.sh > linear.sha256
python3 -B submit_linear.py "$NODE_A" "$NODE_B" --afterok "$SUITE_JOB" "$BUILD_JOB"
```

The [job script](linear.sh) verifies all staged hashes. After all 13
jobs pass, collect sanitized traces in a fresh directory from the
repository root. Preserve the private runtime setup and logs separately.

```sh
d=benchmarks/m4/moving-bins/owners/scaling/linear
python3 -B "$d/replay_linear.py" new-traces --collect "$CAMPAIGN" > new-linear.json
```
