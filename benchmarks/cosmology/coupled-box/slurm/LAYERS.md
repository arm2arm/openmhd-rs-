# Independent force comparison on the recorded sheet

Use 96 separate one-core calculations on the two Newton nodes. This
is a diagnostic of the [pressure failures](../RESULTS.md#force-smoothing-did-not-repair-the-pressure-failure).
Do not advance the gas or resume a rejected step. Test the reference
integrals and coupled example before opening the archived inputs.

Use both 192-step histories at 8³ and 16³, at ε = 1/8, 1/16 and 1/32.
For each pair let L be the last step available in both files. Sample
0, 12, 24, 36, the last output a ≤ 0.3125, 60, floor((60 + L)/2)
and L. Rebuild gas mass per transverse plane from its recorded mean
density. Recover each particle layer's location using the original
label. Keep the 3D stagger between gas and particle sites in y and z.
Use the [original units](../CROSSING.md) and 64³ compensated TSC TreePM
with a fully opened short tree.

Independently remove transverse discreteness by representing the layers
as uniform in y and z. Solve the plane problem twice. First give all
mass zero width in x. Then integrate the gas sources and gas targets
over their full cell widths, keeping the collisionless sheets at their
measured x. For an isotropic spline shell q with radius R q, R = 2.8 ε,
the projected offset is uniform on [−R q, R q]. With d the signed
nearest-image displacement and t = |d|/R, its contribution to the
periodic field per source mass is

    −4π [sign(d) min(1,t/q)/2 − d].

The last term removes the homogeneous background. Integrate with
respect to spline mass using the [radial polynomial](../../../../crates/cosmology/src/split.rs).
Use first and second primitive differences for one or two cell
averages. Verify the integrals across the spline joins and periodic seam.

Require exact coverage counts for the reconstructed catalogue and
absolute errors below 10⁻¹⁰ in each energy component, total force and
transverse force. Compare the particle acceleration with the kick
recovered from unwrapped displacement, canonical momentum and the
Einstein–de Sitter half-kick and drift integrals. Require maximum
absolute error below 10⁻⁷ to allow cancellation. Report any mismatch.
Keep gas force differences in mass-weighted RMS relative to the
original model in each comparison. Also compare the centred difference
of the 3D pair potential with the applied acceleration. Neither
continuum geometry is the simulation's discrete force. This test
does not establish causality or qualify a new gravity update.
