# Replay the integrated transfer audit

The [protocol](PROTOCOL.md) was fixed at `12b9817d2`. The test-only
[observer](../../../../../../../../../../../../../crates/galaxy-sim/src/gas/planar/integrals.rs), [reference](../../../../../../../../../../../../../crates/galaxy-sim/src/gas/planar/integrals/reference.rs)
and [driver](../../../../../../../../../../../../../crates/galaxy-sim/src/magnetic/carried/heat/tests/planar.rs) are at
`50967b0fd0f0855f8d148202582cc110b52e9939`. The x86-64 musl
test executable SHA-256 is
`ab729173cfae4b3d79687312c61e60a4c0ebf288d75905480d9e391b1d7741a8`.
The [controls](rows/controls/) were verified at `b31326b69` before
the [matched profiles](rows/profiles/).

Use Python 3 from the repository root and Matplotlib for the figure.
These commands read archived outputs and submit nothing.

```sh
j=benchmarks/galaxy/stellar-winds/magnetic/shock/subcell/live/clock/timing/motion/feedback/two/integrated
python3 -B "$j/transfer.py" preflight
python3 -B "$j/transfer.py" receipts
python3 -B "$j/measure.py" --csv results/transfer-report
python3 -B "$j/figure.py" results/transfer-report
```

[transfer.py](transfer.py) checks historical workflow IDs, commands,
executable and progress digests, test names and status. Replaying
the [previous reduction](../REPRODUCE.md) verifies the twelve
previous decisions. Controls check an analytic translating and
rotating patch, a moving slab and the full serialized restart
after one ordinary outer interval with and without observation
on quiet tile 11 for all five methods.

[measure.py](measure.py) compares every archived line from START
through ok, including the final restart and gas ledger. Only new
CELLINT, FACEINT and previously unrecorded SAFE lines are removed
for that comparison. Observation ends at the first qualifying gas
endpoint. Positivity and global conservation run through its enclosing
outer step.

## Physical measurement

Use binary64, γ = 5/3, a periodic 6 × 8h × 8h box with h = 6/96,
gravity 10⁻¹², Courant 0.30, four nominal gas steps per outer
interval and quiet site offsets bounded by 0.02 h. The dimensionless
incoming streams have density and speed 1 and pressure 0.6. There
is no magnetic field or divergence diagnostic. An analytic planar
shock of speed s gives three uniform regions separated at x = 3 ± s t.
The observer measures the nearest 128 original labels on each path.
The analytic solution is available only to diagnostics and stopping.

Within a step the site velocities are constant. The observer checks
the periodic endpoint before using the path. At each time node the
[periodic polyhedron clipper](../../../../../../../../../../../../../crates/galaxy-sim/src/voronoi/planar.rs) constructs all
128 cells using all sites. This avoids the candidate's face polygon
builder, jump estimate, predicted crossing times and background
subtraction. The analytic spatial clipping and the native endpoint
mesh machinery are shared with the earlier observer.

For a face from i to j, write d for its periodic offset, n = d/|d|
and a and b for the two generator velocities. A patch of area A and
first moment M relative to i has integrated normal velocity

```text
W = [a · M − b · (M − A d)] / |d|.
```

This follows by differentiating the equality of distances to i and j.
On a patch with axial speed u the relative volume flux is Q = A u nₓ − W.
Outward rates of mass, momentum and energy are ρ Q, ρ Q u eₓ + A p n
and (ρ u²/2 + p/(γ−1)) Q + p A u nₓ. Check the opposite sign using
the older [instantaneous formula](../../../../../../../../../../../../../crates/galaxy-sim/src/gas/planar/budget.rs) in the
reversed frame with first moment M − A d. The actual solver supplies
one shared row. We also check its opposite scatter with donor chosen
again after swapping sides and reversing the signed slip.

Integrate these rates on 16 and 64 equal panels with two Gauss points
per panel. Unseen faces contribute zero at that node. Each accepted
step counts each generator pair once, including opening-only,
closing-only and transient pairs. The cut class uses fine-rule
area integrated over the step. Upstream means downstream fraction
≤ 10⁻¹² and downstream means upstream fraction ≤ 10⁻¹², with mixed
between. A face missed by every fine node has zero weights and falls
in the upstream bin. This convention affects the partition only.
A face missed by both rules and absent at both endpoints is invisible
to this comparison. The reference sensitivity and independent endpoint
volume differences are therefore important.

## Exports

All signed increments point into the measured cell. For an internal
face the lower site index sets the sign. Sum absolute values per face
or per cell and per accepted step before summing through the window.
The signed columns are mass, px, py, pz and total_energy. The absolute
columns are absolute mass, Euclidean momentum norm and absolute energy.
Use units of 128 h³ with unit incoming density and speed.

* `cases.csv` records restarts, clocks, sweep and volume discrepancies
  and final conservation. It also retains the previous tracker
  reversal and feedback residuals where available. `safety.csv`
  includes minimum density and pressure and global relative mass
  and energy drift every step.
  Momentum drift is divided by total mass times unit speed.
* `checks.csv` gives endpoint position error in h, shared transfer
  reversal and cell residual in h³, reversed reference flux in h² and
  group closure in 128 h³. All five limits are 10⁻¹⁰.
  `topology.csv` counts face pairs by endpoint presence.
* `steps.csv` and `windows.csv` retain the four previous windows
  and the full interval by opening s t/h. Boundary and internal faces
  have separate exposure classes. Terms accepted and coarse compare
  the two-row transfer including donor against the fine and coarse
  references. Gap is coarse reference minus fine. Pre_donor omits
  donor transport. Rows gives the two accepted rows minus the exact
  endpoint trapezoid. Time is the trapezoid minus the fine reference.
  Instant keeps the discrepancy at each endpoint separate before
  taking absolute values. Its pooled boundary statistics must recover
  the earlier four reported windows.
* For cells, exact compares the actual gas increment with the change
  in the [exact conservative contents](../../../../../../../../planar/REPRODUCE.md#integrals-and-power-balance).
  Fine_ref and coarse_ref compare the integrated reference changes
  with that same target. Accepted compares the gas increment with
  the fine integral, with contributions from boundary and internal
  faces. Signed row, time and donor contributions must add up.
* `peaks.csv` ranks the two largest absolute errors for each
  quantity per trajectory and reports each fraction of the full
  sum. `events.csv` locates the two largest cell mass errors by
  step and records the corresponding face and cell contributions.
  This ranking is descriptive and was chosen after measurement.
  Step numbers are zero-based in the CSV files.
* `changes.csv` retains **all** paired
  changes including tiny increases, overlapping windows and empty
  exposure classes. The mass comparison takes the absolute value
  of the signed sum, distinct from the absolute column.

## Prepare independent REANA jobs

Use the [Rust build recipe](../../../../../../../../REPRODUCE.md#rebuild-and-prepare-independent-workflows)
at the measured source through creation of `results/shock-solver`.

```sh
python3 -B "$j/transfer.py" controls results/shock-solver results/integral-controls
# Submit and check all seven controls before preparing profiles.
python3 -B "$j/transfer.py" profiles results/shock-solver results/integral-profiles
```

Use one independent REANA job per directory, submitting all ready
cases concurrently with caching disabled and fresh names. Keep new
outputs separate. The historical workflow prefixes are
`om26-msi-c50967b0f-` and `om26-msi-50967b0f-` with the case tag and
`.1` appended. Each requested four CPUs, 4 GiB, four Rayon workers
and one thread each for BLAS, OpenMP and Rust tests.

Two profile uploads were interrupted before execution. For Area on
104729 and Margin on 155921 we restored incomplete inputs and
downloaded and verified both files before starting the same created
workflows. All 22 receipts reported nproc 1, CPU limit `max 100000`
and memory limit 4294967296 bytes. All 66 staged files and repeated
CSV, figure and report reductions matched byte for byte. Formatting,
strict galaxy-sim Clippy and workspace Clippy passed for all targets
and features. The full workspace test suite was not run.
