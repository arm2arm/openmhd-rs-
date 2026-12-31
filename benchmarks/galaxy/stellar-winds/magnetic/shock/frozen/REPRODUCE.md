# Replay the frozen collision checkpoints

The [protocol](PROTOCOL.md) was fixed at
`6fdeae8452408aa7767a148524f051ae63a593cf` on top of the original
[stage experiment](../stages/README.md). The measured source is
`c2fc201c9532d04e5c319361881f47f55b6a7b50`. The [observer](../../../../../../crates/galaxy-sim/src/magnetic/carried/heat/frozen.rs),
[replay](../../../../../../crates/galaxy-sim/src/magnetic/carried/heat/tests/frozen.rs)
and [sampling points](../../../../../../crates/galaxy-sim/src/system.rs)
are all excluded from production builds.

## Inspect the evidence

At repository root use Python 3 for the first four commands. Plotting
requires Matplotlib (3.9.4 for the checked-in figure).

```sh
d=benchmarks/galaxy/stellar-winds/magnetic/shock/frozen
python3 -B "$d/cases.py" receipts
python3 -B "$d/reduce.py" --check
python3 -B "$d/reduce.py"
python3 -B "$d/reduce.py" --csv > /tmp/frozen.csv
python3 -B "$d/plot.py" /tmp/frozen.png
```

The [receipts](rows/) contain workflow name and revision, command hash,
test output and remote execution receipt. Use `xz -dc` for .xz files.
The checker reconstructs each command and verifies workflow, executable,
exit status, output digest and selected test. The reduction verifies the
two original restart hashes, trial time, paired cells, unmodified ordinary
trajectory hashes and [protocol checks](PROTOCOL.md#integrity-checks).
The Rust replay also checks the actual bytes of a complete outer step.
The archives contain digests and per-cell measurements. Regenerate the
two full frozen states in memory from the deterministic prefixes.

An additional check compares sample counts, dt, total starting volumes and
the volume means of F and |F| (F − 1 and |F − 1| for the shock) at both
transport endpoints with the previous [stage logs](../stages/rows/).
For heated cases it also compares signed and mean absolute local errors
for K, p and total pressure before and after settlement. The reported
moment count excludes checks of sample size, dt and volume. The
`--check` option requires these archived moments to match within 10⁻¹².
This replay check is separate from the [failed 288 and 384 comparisons](../README.md#six-archive-comparisons-failed).
The CSV keeps dimensionless fractions. Each row gives the signed mean,
mean of absolute cell values and RMS. For a quantity beginning with
`d_abs_`, its **signed mean** is the change in mean absolute error.

## Raw records

All scalar values use the fixture's dimensionless units. The first
observed gas substep follows any outer sort and gravity kick. Indices
refer to this substep only. The first gas substep has no split, merge
or reordering.

- `CASE` gives the physical case, replay branch, initial total mass and
  gas plus deferred plus magnetic energy. `FREEZE` gives target time,
  previous outer time, actual time, step index and hashes of the system
  and field restart streams.
- `STEP` gives the substep time, dt, cell count and uniform offset
  1 + 2 max|F|. The tracer stores m(F + offset) in slot zero, unused
  in this fixture. The offset keeps it away from the gas positivity
  limiter at field reversals. The slot is cleared after the observed
  step. `OPEN` is the sum of absolute kick work on selected cells.
  The skip branch restores the pre-kick gas and work before rebuilding
  the predictor. `DRIFT` is the tracer total change per gas mass.
- `CELL` records the index, beginning volume, F₀, F₁, transported tracer
  after removing the offset, and stretching rates just after the opening
  kick and just before the closing kick.
- `BUDGET` gives the global change from redistributing heat per total
  mass and the largest per-mass cell discrepancy of paid plus deferred
  against spread heat. `HEAT` records index, mass, raw deficit, local
  payment, local deferral, shared deficit, actual payment and actual
  deferral (all six energies per mass), then density, magnetic pressure,
  gas pressure before payment, hypothetical local gas pressure and
  actual final gas pressure.
- `REPLAY` gives the system and carried-field hashes after the ordinary
  interval then those after the trial. `STATE` is always the **ordinary**
  trajectory. It gives the interval endpoint, step index, relative mass
  change, normalized momentum drift, relative energy change, minimum
  density and pressure, the two [independent divergence measures](../PROTOCOL.md),
  failed fits and linear fallbacks.

## First attempt

Source `35afeae3eb975a8a8855efd238f7726c3099cde1` produced executable
`6215ac77780c1a52df14a6bb78acb134cf9e028f1650ad23b824d4bc579a7252`.
The first eight shock profiles and all three controls finished.
Both sheet branches failed at a harness assertion after the first replay.
The ordinary trajectory advanced from 0.1347775 to 0.1734378. The next
target 0.15 had already been crossed. The harness wrongly required the
current time to precede every target. The correction carries the previous
outer time forward and takes this existing endpoint as the next checkpoint.
It includes a regression control for adjacent checkpoints. Targets,
tolerances and integration are unchanged. The entire two-phase campaign
was repeated on one corrected executable.

[First-attempt records](rows/first/) keep both failures, the three
controls, and a compact record of each successful shock profile. For
the latter the output through the test result marker is shared with the
rerun. Each first record retains its own timing suffix, command digest
and receipt. The checker verifies the reassembled first output against
its original SHA-256 and compares both failed sheet prefixes with the
reruns. During initial submission two workflows remained in the created
state. The missing solver part for heat-96-skip was uploaded. All
inputs for it and long-192-full were downloaded and verified before
starting each existing workflow once.

## Build and stage

Use the [cross-build steps](../REPRODUCE.md#rebuild-and-prepare-independent-workflows)
at the corrected source, stopping after the binary copy. The same Apple
Silicon toolchain, locked dependencies and compiler profile apply. Keep
the scripts from this checkout. The measured executable SHA-256 is
`5211acc52b58f43314a245b0f13d9e11c38439b95cffe7449fd44cade3c3e7a0`.
An independent build may differ. The following commands only stage inputs.

```sh
d=benchmarks/galaxy/stellar-winds/magnetic/shock/frozen
python3 -B "$d/cases.py" controls results/shock-solver results/frozen-controls
python3 -B "$d/cases.py" profiles results/shock-solver results/frozen-profiles
```

The measured binary reproduces all 39 submitted files exactly. Submit
the three independent controls to REANA concurrently, each with a fresh
name and caching off. Only once the receipts and control tests pass,
submit all ten independent profile workflows concurrently as in the
[earlier study](../REPRODUCE.md#rebuild-and-prepare-independent-workflows).
Keep new receipts separate. Each workflow requests four CPUs,
four Rayon workers, one thread for the test harness and each numerical
library, and 4 GiB. The receipts report nproc of 1, CPU limit
`max 100000` and memory limit 4294967296 bytes.
