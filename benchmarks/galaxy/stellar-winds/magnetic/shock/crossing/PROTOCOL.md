# Does the startup result survive new initial meshes?

Registered at `ee68253b0` before any of these measurements. The
[previous study](../core/README.md) used one 8³ tile with seed 11.
Keep its trajectory as a replay check. Test three new deterministic
tile realizations with seeds 104729, 130363 and 155921 in the same
generator, distinct initial states with the same perturbation law.
Treat each tile as one sample. Its repeated copies along x, individual
cell labels and different resolutions do not give independent trials.

## Cases and decision

For each of the four seeds run the original moving and quiet moving
setups at N = 96, 144, 192, respectively ±0.20 h and ±0.02 h per
coordinate using the same random draws. Keep the [registered rotating
return](../precision/PROTOCOL.md), h = 6/N, side lengths (6, 8h, 8h),
periodicity, binary64 units, γ = 5/3, μ₀ = 1, incoming density and
speed 1, p = 0.6, Bz = 0.8 near the centre, heat, damping, gravity,
clock, pressure-ratio guard and t = 0.6 endpoint. Keep the same five
samples and [checks and limits](../core/PROTOCOL.md#coupled-cases).
Compare initial geometry hashes and pair labels within a seed and N.
Require the six seed-11 gas and field restart hashes at input and
endpoint to match their previous runs exactly. Never substitute
another seed or replace a guard stop with its last good state.

Apply the original reduction screen independently to each held-out
seed. Require lower volume-weighted mean absolute core F error at
all three N, ≥20% reduction at N = 192 and no increase of core F RMS
there. Require ≤0.1 percentage point penalty at N = 192 for core
entropy-proxy MAE and primary p and Bz MAE. Report every comparison
including core Bz separately. Call the screen repeatable only if all
three held-out seeds pass. A repeated Bz penalty in the core at all
three new seeds is grounds to retain the original as a mandatory
comparison even if the screen passes. Do not change solver defaults
or claim a general improvement. Use the actual range and paired
differences by seed. Do not fit convergence orders or treat these
three samples as a statistical population.

## First crossing

Track the two original columns on either side of the centre by
immutable system ID through every accepted gas substep and reordering.
Use separately the nearest 128 labels (initial unperturbed |x|/h =
0.5) and the next 128 (1.5). Positions are cell centroids, x relative
to the collision plane. Pair exactly the same labels between runs
with equal label weights. These are control volumes that exchange
mass. Keep the ordinary Eulerian volume-weighted core and primary
metrics separate.

Define crossing by the first completed substep with |x| ≤ s t, for
the exact shock speed s. Record the immediately preceding and following
states, the first gas endpoints with s t ≥ 2 h and 4 h, the start and
the endpoint. Keep the actual times and count re-exits. Report any
missing crossings. This locates the passage of the analytic front,
not an exact switch in the state of a numerically broadened shock.
Reference F = Bz/(0.8ρ) to unity. Compare entropy K = p/ρ^γ with
the initial value upstream and the downstream jump after passage.
Use the same downstream K reference throughout when measuring the
excess from the exact jump, including the initial deficit.

For each label measure the signed logarithmic entropy increments
during gas transport (after the opening kick to before the closing
kick), magnetic heat payment, and other changes (kicks and between
substeps, including any reorder). Use the exact identities

    ln(F/F₀) = ln(Bz/Bz₀) + ln(V/V₀) − ln(m/m₀)
    ln(K/K₀) = transport + payment + other
    ln F = ln(Bz/Bz*) + [ln(K/K*) − ln(p/p*)] / γ.

Stars denote the exact downstream state. Require ≤10⁻¹⁰ closure.
Compare signed excesses by stage, mean absolute errors and their
changes. A negative signed change can coexist with larger absolute
errors. Keep non-positive tracked fields visible as failures.

## Intervention and controls

At N = 192 for all four seeds and both jitters, run an additional
paired control paying each cell's own booked magnetic energy shortfall
through the first outer step ending at or after 2 h / s. Suppress only
the two neighbour redistributions during this interval. Restore normal
spreading for all subsequent steps. Retain the same floor, deferred
account, energy closure, magnetic work, force, damping and guard.
Require identical initial restart hashes in each comparison. Test the
effect on the first two columns and on the whole endpoint. Flag a
consistent effect if the signed shift in core F MAE has the same
direction and reaches 0.2 percentage point at every held-out seed
for a given jitter. Keep this causal test separate from the decision
about site offsets. The intervention changes the subsequent gas,
magnetic state and timestep history together.

First pass jump, rotating pressure balance, energy, production guard,
original observer, seed/label and direct-payment controls on one
release executable. Submit the 24 ordinary and eight intervention
cases concurrently after preflight, one REANA workflow per case.
Use four CPUs, four Rayon threads, one test and BLAS thread, 4 GiB
each. Retain all unchanged old failures and raw receipts.
