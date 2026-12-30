# Does keeping Local only on the rim survive the next interval?

Registered on 30 December 2026 UTC at `fc65f40ec` for issue #9.
Keep the [original experiment](../../PROTOCOL.md), [earlier
reversal](../reversal/PROTOCOL.md) and [shared-face interventions](../face-zones/PROTOCOL.md)
including the auxiliary amendment, the failed raw-field identity
assumption, all numerical limits and the fixed periodic tube.
This is a diagnostic using the known axis. No production or
acceptance decisions.

## Two matched windows

Use the verified paired frames at 11/1024, N = 16 step 11 and
N = 32 step 22. Recompute the exact auxiliary origin from the
original short Drift prefix. Require the complete starting frame
and every original Drift plus Local endpoint through tick 13 to
match the archived bytes. Preserve the 17 prior Drift and Local
control observations for each interval.

At each common tick j = 11 or 12, use the periodic transverse
distance R of a shared face centroid from the advected axis at
j/1024. Keep Local on 0.2375 ≤ R < 0.3625 only. Use Drift elsewhere.
Apply the same selection to both traces at both Heun stages and
keep the tick's choice for both fine substeps. This is the
complement of restoring Drift only on the rim in the previous
experiment. The gas, material traces, epochs, time steps, auxiliary
states, HLLD solver, discrete curl and two screened passes all
remain those of the previous experiment.

Measure both responses on each native interval.

* First hold the incoming Local magnetic state and Local predictor
  fixed. Record the conditional response with the common Local raw
  curl, plus the rule's own raw rate and screened field. Reset each
  step to the archived trajectory as in the earlier face comparison.
* Start the second calculation at the same Local frame at tick 11.
  Use the selected faces to advance its own magnetic predictor,
  transport its own vector potential and cleaning scalar, recover
  its own screened field and carry this state into every following
  step, including the second fine substep. Keep Drift gas fixed.
  Check every switched row against both original face rules evaluated
  on the actual incoming and predictor fields at each stage.

## Measurements and interpretation

Compare the axial ratio N = 32 minus N = 16 at ticks 11, 12 and 13
and its change over each window. Report whether both changes are
positive and whether both resulting separations are positive.
Compare with the original Local and Drift controls. Separately
add both conditional fine changes before subtracting the coarse
one. Compare the actual carried changes with those hypothetical
responses. Keep the target, orthogonal projection, screening and
native EMF splits and all measured signs.

Use the earlier normalized energy, mean field, shifted-seed
translation and three independent RMS divergence measures. Flag
larger energy loss, translation error or divergence relative to
the Local control on each grid at each common endpoint. Keep
the comparisons with Drift. Verify sampled gas mass, momenta and
energy, pressure and density, induction exchange, recovered gas
pressure, HLLD fallback, CFL, spectral prediction, solve residual
and signed closure at the registered limits. The second magnetic
state is a shadow on the same gas. Gas conservation alone cannot
validate a coupled update using the new field.

Record the number of face choices, two shared-face stages per
step, and elapsed time for one complete magnetic replay of each
path inside the same observer. Report the scope of the timing
and the entire workflow costs separately. No speed or scalability
claim. The printed curves are clipped at these times.

## Execution

Use the earlier cross-build, formatting and strict Clippy. On
REANA require one small paired Rust control of selectors, carried
updates and exact replay, plus independent reader controls for
trajectory identity and signed changes. Use one CPU and 3 GiB
per control. After all pass submit two independent workflows
concurrently, one per grid. Each observer shares the actual
accepted gas steps between its paired calculations. Request
four CPUs, four Rayon workers and 16 GiB each. Preserve the
paired snapshots with independent summaries and hashes. Use one
final REANA reduction job at one CPU and 3 GiB. Keep support
libraries and harness at one thread and bound commands at 900 s.
Recover failed uploads only under their original workflow IDs.
Keep all failures and stop escalation on any failed prerequisite.
