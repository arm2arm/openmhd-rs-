# Replay the pressure comparison

The [protocol](PROTOCOL.md) was fixed at `3b927a037`. The test executable
used source `743bc4ab0f00ad6c1da0cdc569039584aa6869fe` and SHA-256
`f8a879b38a654e28b0581ae3d8e8c6e091e2a52615c39b69352076562845050e`.
The [observer](../../../../../../crates/galaxy-sim/src/gas/planar/exchange/pressure.rs)
reads the [existing shock experiment](../../../../../../crates/galaxy-sim/src/magnetic/carried/heat/tests/planar.rs)
through the test-only [boundary loop](../../../../../../crates/galaxy-sim/src/gas/planar/exchange.rs).

From the repository root with Python 3 and Matplotlib for the figure

```sh
d=benchmarks/galaxy/stellar-winds/magnetic/shock/pressure
python3 -B "$d/pressure.py" receipts
python3 -B "$d/handoff.py" --csv results/pressure-report
python3 -B "$d/plot.py" results/pressure-report
```

[pressure.py](pressure.py) verifies the workflow names, script digests,
solver and output hashes and test results. [handoff.py](handoff.py)
removes only the extra PRESSURE rows and compares every remaining
record from START through ok to the [front archive](../front/rows/profiles/).
It then replays that archive against its earlier exchange and planar
checks. All measurements use the same [physical states and units](../planar/PROTOCOL.md),
[analytic patch integration](../planar/REPRODUCE.md) and
[old and new exchanges](../front/REPRODUCE.md).

## Reading the pressure sums

Each row starts with PRESSURE, step (from 0), end (old 0 or new 1),
class (upstream 0, cut 1, downstream 2), face count and summed weight.
Each patch contributes its area times half the timestep divided by
128 h³. Within one evaluation the timestep and normalization cancel
in a mean. Two evaluations at the same time can have different weights.

* Eight weighted pressure sums give C, T, G, A, E, volume-averaged
  pressure, F and exact patch pressure P as [defined here](PROTOCOL.md).
  A is set to zero on old evaluations. The mass, momentum and energy
  integrals give E through the ideal-gas EOS. The volume-weighted
  pressure averages the two physical pressures directly. Their
  difference measures kinetic energy lost when averaging across
  streams with different velocities, multiplied by (γ−1)/V.
* Five weighted changes give A, −T, I, ΔG and ΔF across the previous
  new to current old evaluation. The next five sum each magnitude
  before averaging. All ten are zero on the initial old evaluation
  and all new evaluations. One pair of persistent IDs identifies
  a face in this box. The observer rejects duplicate or missing
  pairs, class changes and mismatched geometry. The final new
  evaluation has no following old sample.
* Three maxima check the match including any inter-step pressure
  source I, the pressure identities and the two flux controls.
* Four signed and four absolute mass errors and four skipped counts
  give the trials in protocol order. Each trial shares the native
  frame and keeps all other primitives. Each absolute error is
  taken after summing the patches of one face. The reference uses
  the exact rotation-dependent frame at each patch centroid.
  `exact_ratio` imports the exact planar pressure contrast and
  gives no general-purpose shock locator.

The CSVs give each case's worst checks, every stage by class, all
nonempty upstream handoffs, the initial and reversal events,
area-time pressure means by window and
all individual window screens. The event file gives **transfers**,
positive into the central labels. The stage and screen files give
**errors** after subtracting the reference. Dominance uses the
absolute sum over faces for each contributing term and the sign of
its signed sum. No contribution is assigned to the jump itself.

## Rebuild and resubmit

Follow the [Rust build recipe](../REPRODUCE.md#rebuild-and-prepare-independent-workflows)
at the measured source through creation of `results/shock-solver`.
With the scripts in this checkout, prepare the independent workflows.

```sh
python3 -B "$d/pressure.py" controls results/shock-solver results/pressure-controls
python3 -B "$d/pressure.py" profiles results/shock-solver results/pressure-profiles
```

Submit each case directory with its own fresh workflow name and
caching disabled. Submit the six controls together, check all receipts
and only then submit the six profiles together. Retrieve `progress`
and `receipt` from each workflow. Historical names begin with
`om26-msp-c743bc4ab-` for controls and `om26-msp-743bc4ab-` for
profiles, followed by the case tag and `.1`. Each declared four CPUs,
4 GiB, four Rayon workers and one thread each for BLAS, OpenMP and
Rust tests. Five controls initially stopped in the created state
during upload. Their inputs were restored, downloaded and checked
against the local bytes before starting those same workflow IDs.

## Observed checks

All 12 jobs finished with status 0. All 36 generated input files
matched the submitted copies. Each receipt reports `nproc=1`,
CPU limit `max 100000` and 4294967296 bytes. No dedicated reservation
is inferred. The control restarts agree exactly. All 129 steps and
174,712 boundary evaluations matched, with 83,371 pairs at consecutive
stage boundaries. Face matching residuals were at most 6.22 × 10⁻¹⁵,
the two flux checks at most 2.23 × 10⁻¹⁶ and the independently
recombined pressure terms within 9.37 × 10⁻¹⁵. No trial pressure
was skipped.

Endpoint mass, momentum and total energy residuals (including the
owed-energy tracer) were at most 5.33 × 10⁻¹⁵, 1.16 × 10⁻¹⁵ and
2.05 × 10⁻¹⁴ respectively. Gas density and pressure remained above
0.329 and 0.143 at the outer endpoints. No step retried. The separate
swept-volume residual reached 5.44 × 10⁻⁹ h³ as before. Magnetic
divergence is inapplicable.

Repeated reductions gave byte-identical CSVs and figures. The
previous front report and historical integration replay reproduced
exactly, including the six of eighteen archived undamped N ≥ 192
differences outside ±0.00005. Formatting, strict galaxy-sim Clippy
and all-target, all-feature workspace Clippy passed. The full
workspace test suite was not run.
