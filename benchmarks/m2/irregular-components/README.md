# Which component changes the divergence of a localized curl?

## Protocol of 20 December 2026 UTC

The original seed-1 periodic unit-box potentials have only a z component.
Their magnetic field has constant $B_z=0.4$, including the imposed mean.
The [two-cap](../irregular-feasibility/) and [three-cap](../irregular-nonlinear/)
16³ diagnostics can vary **all** shared trace components. For each
independently verified archive, check each potential once. Keep the
original binary64 code units, cubic fields, reference averages, geometry
and raw limits. No evolution or physical solver is involved.

Separate each archived magnetic field into $P=(B_x,B_y,0.4)$ and
$Z=(0,0,B_z-0.4)$. Each diagnostic $D$ sums contributions by component.
The limited-face contributions use componentwise extrema. Consequently
$D(B)=D(P)+D(Z)$ for this split, even though arbitrary superposition
would fail for the limiter. Use the same native Rust observer with fresh
coefficients on both parts. Compare all signed responses with independent
reconstruction and the archived total to $10^{-12}$ scaled. Check
the original harmonic mean, paired face sums, reference uncertainty
and the actual mean of $Z$. Reject inconsistent identities or data.
Retain the weighted RMS values, cap differences, signed interaction
$2\langle D(P),D(Z)\rangle_V$, physical L1 and maximum and RMS z errors.
Check the squared RMS identity with a $10^{-12}$ relative or absolute
floor. Verify the constant case and rejection of altered samples first.

This is a diagnostic decomposition of already measured vectors. $P$
is not asserted to come from a shared trace or sampled potential.
Stripping a component cannot count as a correction or acceptance.
These checks do not change the original results, extend a failed
refinement or establish necessity for other fields.
