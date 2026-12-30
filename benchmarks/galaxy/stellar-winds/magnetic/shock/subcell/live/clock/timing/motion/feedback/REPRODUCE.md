# Replay one interval with live shock feedback

The [protocol](PROTOCOL.md) was fixed at `eb9150bb6`. Test-only
source `4ba968e86d351bb5defdb2b07f32370898ca143d` produced the
measured binary with SHA-256
`d47ea2eb3f9c01c53b4c280c9d82f8b8b05d6036c69330738f37e66744022a43`.
Read the [REANA packets](rows/) from the repository root with
Python 3 and Matplotlib for the figure.

```sh
f=benchmarks/galaxy/stellar-winds/magnetic/shock/subcell/live/clock/timing/motion/feedback
python3 -B "$f/interval.py" receipts
python3 -B "$f/assess.py" --controls
python3 -B "$f/assess.py" --csv results/feedback-report
python3 -B "$f/figure.py" results/feedback-report
```

[interval.py](interval.py) checks historical workflow names, script,
solver and progress digests, test identity and completion. [assess.py](assess.py)
requires the previous twelve [moving-face projections](../README.md)
and all seven controls before comparing the live cases. Native,
Area and Margin reproduce the original setup, input hashes, gas
steps, tracking and mass ledgers through this interval, plus all
512 initial and first states and first-step budgets. Both tracked
controls reproduce the archived first MOTION record. The earlier
archive lacks the individual first-step increments. The read-only
controls supply these in ESTIMATE.

## Fixture and checks

Use the [same gas-only tile](../../../../../../planar/PROTOCOL.md),
seed 104729, N = 96, h = 6/N, offsets up to 0.02 h and periodic
box 6 × 8h × 8h. Gas density and speed are 1 initially, pressure
0.6, γ = 5/3 and gravity 10⁻¹². Use binary64 in dimensionless
units. The native Courant setting is 0.30 with four nominal gas
steps per outer interval. The [driver](../../../../../../../../../../../crates/galaxy-sim/src/magnetic/carried/heat/tests/planar.rs)
advances one ordinary outer interval. Individual gas step times
can differ across methods. No magnetic field is present.

* SAFE gives the step index, minimum density and pressure over
  all 6,144 accepted gas cells and the mass, momentum and energy
  drift from the step opening. END checks these through the final
  gravity kick and includes owed energy, floor and retries.
  Relative mass and energy changes use the initial value for each
  comparison. Momentum uses the norm of the change in units of
  starting mass times unit speed. Every tracer flux must be zero.
  `outer.csv` includes the closing restart and site hashes.
* FEED records the index, supported opening faces, paired faces,
  selected faces, interior crossings, absent samples, largest
  absolute integrated change per h³ and worst geometry, reversal
  or insertion residual. `steps.csv` also retains times, step
  lengths, travel and entropy for both groups.
* The [observer](../../../../../../../../../../../crates/galaxy-sim/src/gas/planar/probe.rs)
  records five raw increments per labelled cell on the unchanged
  tracked first step. `changes.csv` compares these with the measured
  live differences divided by h³. The first mesh and first time
  must agree across all runs. The later comparison uses the common
  outer time and each run's own geometry.
* FIRST and LAST use the [conservative gas budgets](../../../../../../planar/REPRODUCE.md#integrals-and-power-balance)
  at the accepted gas endpoints before settling gravity work.
  `cases.csv` retains worst residuals. The largest geometric and
  insertion residual was 3.06 × 10⁻¹⁴ or less against 10⁻¹⁰.
  The swept-volume residual is reported separately as before.
* `cells.csv` includes density, pressure, reference values and
  signed errors. `endpoints.csv` has the signed and absolute
  group means. `contrasts.csv` preserves each pairwise change.
  `screens.csv` uses ≥20% central entropy improvement and ≤0.005
  other-label increase separately at each endpoint against each
  baseline. The original two-spacing endpoint was never reached.

## Prepare independent jobs

Follow the [Rust build recipe](../../../../../../REPRODUCE.md#rebuild-and-prepare-independent-workflows)
at the measured source through creation of `results/shock-solver`.
Use the current scripts to stage the cases in new directories.

```sh
python3 -B "$f/interval.py" controls results/shock-solver results/feedback-controls
python3 -B "$f/interval.py" profiles results/shock-solver results/feedback-profiles
```

Use one REANA job per case, fresh names and caching disabled.
Submit the seven controls concurrently and check the physics
and archive comparisons above. Only if all pass submit the two
profiles concurrently. Save `progress` and `receipt` separately
from the historical archive. Each job specifies four CPUs,
4 GiB, four Rayon workers and one thread each for BLAS, OpenMP
and Rust tests. Historical names start with `om26-msf-c4ba968e8-`
or `om26-msf-4ba968e8-` followed by the case tag and `.1`.

The Margin split submission stopped at created. We downloaded
and verified both inputs before starting that same workflow.
All nine receipts report nproc 1, CPU limit `max 100000` and
4294967296 bytes. Restaging the binary reproduced all 27 input
files. Repeated CSV and PNG reductions matched byte for byte.
The older [undamped comparison](../../../../../../integration/README.md)
retained six failures. Formatting, strict galaxy-sim Clippy
and all-target, all-feature workspace Clippy passed. The full
workspace test suite was not run.
