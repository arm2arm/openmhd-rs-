# A fixed-trajectory comparison needs the missing substeps

**Stop at the coverage check.** The 8168 archive has a state at step
130 and a summary at step 140. The next state is step 190. The 59
intermediate outer states and all intervening accepted gas substeps
are absent. The interpolation contrast and its interaction with the
curl are **unmeasured**. No motion was interpolated, no new evolution
or cluster job ran and no acceptance rule changed.

The [plan](PLAN.md) was committed at 5399e1f969f90fc44464a292653cfa8553006d66
before the [local audit](coverage.txt). The earlier onset estimate was
already known. The audit uses the small Git records at ce9a5f656 and
the serial 8168 source at 2b2b74b8087cd685b87c49c2ffe336d149a3d725.
It does not reload raw archives or recompute any fit. From this folder,
`python3 -B coverage.py` reproduces the text with the standard library.

## Timing and location supported by the records

Of 64 printed 8168 epochs, 52 match the original at the printed scale
factor. Peak fields first differ at step 3 (factor 1.002415). The
first **observed** doubling relative to the original is at step 140,
a = 0.131633 (2.0594), after 1.8089 at step 130. At 140 the peak is
5.2635 seeds against 2.5558 originally. There is no peak index in
that row. Earlier transient crossings cannot be excluded. The first
matched RMS and pressure doublings are at steps 316 and 433.

The following comparisons change only the curl readout of **each
saved 8168 potential on its own fixed mesh**. W and N use the wide
and near weights respectively. Peaks are magnitudes in seed units.
The last column is the volume RMS of the paired vector difference
divided by the wide RMS. Row numbers are zero based.

| Step | a | W peak (row) | N peak (row) | Density at N peak / mean | Relative RMS difference |
|---:|---:|---:|---:|---:|---:|
| 56 | 1/21 | 1.222 (7758) | 1.310 (15720) | 2.10 | 0.0265 |
| 89 | 1/11 | 1.707 (6766) | 2.098 (11739) | 5.71 | 0.0624 |
| 130 | 1/8 | 2.438 (6761) | 4.244 (15822) | 17.11 | 0.0950 |
| 190 | 1/6 | 4.869 (15820) | 53.507 (15821) | 11.36 | 0.1827 |
| 241 | 1/5 | 34.339 (12913) | 57.474 (15816) | 60.51 | 0.2614 |
| 316 | 1/4 | 263.89 (15852) | 3669.34 (12905) | 188.85 | 2.6496 |

The first saved N/W peak ratio above two is at step 190 on **both**
archives, 10.99 on 8168 and 4.45 on the original. The maxima are
at different cells. One same-cell bound still follows directly.
At 8168 row 15821 the wide magnitude cannot exceed the global wide
peak of 4.869. The field-vector difference there is therefore at least
48.63 seeds by the reverse triangle inequality. The near pressure
maximum at this epoch is only 1.86e-6, at row 6691 and density 0.573
times mean. There are no recorded linear fallbacks yet. These data
establish sensitivity to the readout. They cannot identify the cause
of the evolving potential or the first growing cell. Even without
a sort between 130 and 190 the peak changes rows. The histories are
independently coupled, so crossing their readouts cannot isolate a
transport effect. The material run changes the gauge as well.

## Why snapshots cannot supply the trajectory

Source paths below are relative to crates/galaxy-sim at the serial
revision above. Inspect with `git show 2b2b74b80:crates/galaxy-sim/src/cosmic.rs`
and likewise for the other paths.

* examples/cosmic-box.rs lines 395–445 and 1312–1437 save site, gas
  state, centre, volume and dark rows, plus a bound magnetic sidecar
  at selected epochs. Other history rows give aggregate quantities.
  Restart files are replaced, and the final pair duplicates the last
  snapshot. The [manifests](../local-trace.json) contain the digests.
  No adjacent outer states exist in any of the three archives.
* src/cosmic.rs lines 1010–1094 choose ds from the remaining drift and
  gas and magnetic Courant limits. Rejected moves halve a step. Each
  accepted update uses gas after an opening half push, then the moved
  gas before the closing half push. It applies the realized damping
  increment and substep expansion. A printed outer step is not a
  count of these updates.
* src/magnetic/carried.rs lines 317–389 use both centre positions,
  velocities and velocity gradients for the Heun departure and its
  Jacobian. The same fit supplies both the limited interpolated value
  and a gauge derivative. A changed curl in a coupled run can also
  change force, heat, damping and clock. A straight line between saved
  centres would invent the slip, intermediate stencils and Jacobians.
* examples/cosmic-box.rs lines 115 and 1404–1414 and src/cosmic/order.rs
  lines 126–180 reorder gas and potential together every 64 steps.
  Across a sort, matching the same array index is invalid. The next
  sort after step 130 is at 192. Missing motion alone blocks even the
  sort-free window.

## Controls and standing failures

The uniform seed and zero initial contrast hold. All 18 original
readouts match their repeated controls, and no static fit is omitted.
Rest drift is zero and the maximum transverse RMS drift is 3.00e-15.
The audit rejects missing, duplicate and nonfinite static records.
These are checks of existing results. The fixed-trajectory duplicate,
zero-slip and interaction controls have no data to run on.

Both pressure stops remain in force, after the last printed steps
567 and 477. Neither trial has a z = 0 verdict. The [original record](../original.json)
still has six internal passes and ten of thirteen AREPO passes.
The failures remain 1.72 and 1.55 versus 1.25 in the first two
density bins and 2.04 versus 2.0 at 100–320. No candidate, larger box
or change to the separate vector-potential question follows.

## Smallest useful new diagnostic, subject to approval

One instrumented 32³ segment in memory from the 8168 a = 1/8 pair,
ending **after ten outer steps**. Use the original next epoch 1/6
when stepping. Forcing a terminal epoch of 0.131633 would change the
clock. Use a single live near driver and the [passive arms](PLAN.md)
at accepted substeps only. Reuse its ordered geometry, kinematics,
expansion and damping increment. Vary only the interpolation in
Fit::at, keep the near gauge derivative operator fixed, and cross both
curl readouts before reducing same-cell differences. Record a digest
of the shared inputs, peak cell neighbourhood, controls and scalar
contrasts per substep. No full trajectory dump is needed.

This would measure a **new shared path**. The saved state omits the
previous Courant pace. Universe::new initializes it from gas alone,
while longest uses it and flow_magnetic updates it from both limits
(src/cosmic.rs lines 316, 820–837 and 1022–1024). An exact continuation
of the old path cannot be assumed. Require the registered controls
and agreement with the printed step 140 physical row, excluding
wall time. Stop on any mismatch or guard. Even agreement cannot
authenticate historical intermediate states. The segment isolates
incremental growth around the first printed doubling only. Earlier
history is already present in A at step 130.

**Planning estimate, no allocation.** The archived 48-core clock rose
from 92.5 to 98.4 seconds in this window. Allow 15–45 seconds for
restart, extra fits and controls at 48 CPUs, 48 GiB, cap two minutes.
Allow 2–4 minutes for one release executable at 12 CPUs, 32 GiB,
cap six minutes, based on the [previous build](../feedback/JOBS.md).
Total estimate 0.6–1.4 allocated core hours, maximum 2.8, or about
2¼–4¾ minutes from launch excluding queue time (Berlin). No retry
or extension implied. This audit added zero cluster hours. The
cumulative cost remains 61,240 allocated core seconds (17.011 hours).
