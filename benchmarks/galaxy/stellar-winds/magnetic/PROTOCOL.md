# Matched isolated magnetic discs

Registered on 27 December 2026 UTC, before the first magnetic input checks.
The owner chose a peak field of **0.1 μG in each disc**. Use the same
two [500 Myr samples](../FIVEFOLD.md), five Myr output spacing, halo,
stars, ambient gas, force resolution and random streams. Keep the two
feedback prescriptions unchanged. Each galaxy lives in its own closed
500 kpc box. Compare the four runs at the same physical time.

## Initial data

Use the original sealed frame zero files. Their SHA-256 digests are

| Feedback | Frame zero |
| --- | --- |
| Thermal | `f5dd7f742abca5a2f339a8bab38c66b38607c181af13e93f94365c4eb9ec689a` |
| Kinetic | `330de79cdb9d975397e8a4833d0c9b526176bbf1d5cd1d0e6b60f62af72a8de4` |

The [shared gas and particle bytes](../fivefold/initial.py) have SHA-256
`5f5a0310a264d9835376a2e6cfb3532bba857115904433c3c4a4cb527479c573`.
Regeneration is permitted only with exact agreement. Check model, stellar
target, gas identifiers, time, closed box, finite thermodynamics and
sample counts. Reject mismatches before creating any field output.
Keep a digest of the magnetic data in stable cell order for each run.

Choose the smooth compact potential of
[the conducting box, B2](../../../../docs/galaxy/BOUNDARY_MHD_SPEC.md#3-coordinates-physical-wall-conditions-and-field-topology)
with an ellipsoidal support. For coordinates relative to the box centre
in kpc set `s = (x²+y²)/R² + z²/H²`. I chose R = 9 kpc and H = 0.6 kpc,
three radial scale lengths and twice the old stellar scale height.
This is a test of a weak, azimuthal seed. It assumes no mean field,
external magnetic flux, dynamo equilibrium or primordial field.

For s < 1 let `f = exp(-1/(1-s))`. Outside, f and all derivatives vanish.
Set `A = (0,0,C f)` and the initial cleaning scalar to zero. The analytic
curl is `2 C f (-y,x,0) / [R² (1-s)²]`. The midplane maximum occurs
at `s = 1/√3`, from `1 - 3s² = 0`. Choose C from this maximum,
using 1 μG = 10⁻¹⁰ T and the
[galaxy unit map](../../../../docs/galaxy/GRAVITY_PARTICLES_SPEC.md).
Evaluate A at the volume centroid. Use the analytic curl only as a
reference. An evolving run must derive its B from the bounded numerical
curl of A. Initialize its conserved energy by adding V |B|² / 2 once
while holding the original thermal energy and all gas momenta fixed.

## Order and failure conditions

1. On REANA check the peak and SI energy conversion within 10⁻¹²
   relative, an independent centred finite difference curl within 10⁻⁷
   of the peak, exact compact support, a regular axis and tangential
   orientation. Reject invalid metadata and mismatched or damaged inputs.
   Use separate workflows for each independent case. Repeat frame zero
   independently for each prescription. Verify identical ID, potential
   and cleaning data, a nonzero sampled peak within 1% of the analytic
   value, no exterior field, and positive finite pressure. Report
   magnetic energy, maximum magnetic to gas pressure, the maximum in
   ambient gas and the fastest Alfvén speed. Flag any locally dominant
   magnetic pressure for equilibrium review before moving the mesh.
2. Follow [M2d in its registered order](../../../../docs/galaxy/BOUNDARY_MHD_SPEC.md#12-outflow-integration-decisions-still-open-and-first-tasks).
   Require the independent wall, constrained fit and adjoint reviews,
   physical wave, gauge, cleaning, reflection and moving geometry evidence.
   Preserve every original limit. A seed file cannot satisfy these gates.
3. Before coupling sources require matched zero-field controls, magnetic
   force and induction controls, conservative face exchanges, positive
   pressure, the wall work and momentum ledger, moving volume balance,
   rollback, and both curl-based and independent face divergence reports.
   Check transfer of A and the cleaning scalar on split, merge and reorder.
   Rebuild curl at fixed total energy. Gravity and stellar sources must
   leave A with the gas, exclude magnetic energy from the available heat,
   and preserve the thermal or kinetic feedback budget. Check exact
   same-build restart in both modes. Keep the gravity, live source,
   equilibrium and domain controls of the isolated profile.
4. Only after these prerequisites pass submit two independent 5 Myr
   restart pilots followed by the two continuations through 500 Myr.
   Retain all 101 states per run, raw ledgers and failed trials.
   Report the existing wind and bar diagnostics alongside field strength,
   magnetic energy, magnetic pressure support and both divergence measures.
   Do not interpret vertical gas crossing as escape from this closed box.

## Second input, registered before the repeat

The 0.6 kpc trial at 2d1e06cd5d6a1e589798f0f6b8c3d9889eafe559 failed
the pressure check in **both** initial conditions. See the [thermal](first/thermal.log)
and [kinetic](first/kinetic.log) REANA records, workflows
`oc3-magini2d1e06c-thermal.1` and `oc3-magini2d1e06c-kinetic.1`.
The maximum magnetic to thermal pressure ratio was 2.62149 in the
atmosphere. The peak and cell field hashes agreed. No step was taken.

The archived frame-zero centroids show that the nearest atmospheric
centre to the plane in the inner 9 kpc is about 0.140 kpc away. The gas
layer flares. Near the initial peak at 6.84 kpc, the median |z| of
disc cells is about 0.098 kpc and their mean cube root of volume about
0.146 kpc. The stellar height used for the first cutoff was too large
for the gas close to the centre.

Repeat with **H = 0.125 kpc**, retaining R, the 0.1 μG peak, the same
smooth ellipsoidal potential, gas, particles, model and every limit.
Additionally require zero analytic field at all atmospheric centroids.
Report how many cells sample nonzero B. The vertical support near the
peak is only about ±0.081 kpc, comparable to a cell. Check the numerical
curl, halo contamination and vertical resolution explicitly before any
evolution. Analytic agreement alone cannot establish that this thin
seed is resolved.
