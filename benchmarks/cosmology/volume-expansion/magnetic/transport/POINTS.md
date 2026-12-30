# Separating the remaining dark matter work

Registered on 30 December 2026 UTC before reducing any new histories.
Use the same reference and [transport runs](PROTOCOL.md) if all
prerequisites pass. No additional force calls or trajectories. Leave
the registered source comparison unchanged.

Rebuild the long potential and point diagonal with the [independent
hat integral](../../ASSIGNMENT.md) on every stored boundary. Retain the
endpoint checks for normalized mass assignment, point pairs, mixed and
separate species and full deposition. In each Cartesian direction
transpose that axis onto x, call the [spectral derivative](../../SHAPE.md)
with the matching Nyquist plane removed, and transpose back. Use all
three force components even for a one-axis seed. Gather them on the
actual particle CIC stencils and check reciprocal PM force including
the gas.

Decompose each particle kinetic kick with its actual average momentum.
At opening use m K₀ gPM · (q₀ + K₀ g₀/2) for the PM component and at
closing use m K₁ gPM · (q₁ − K₁ g₁/2). Here K denotes the appropriate
cosmological kick factor and g the total acceleration. All particles
drift with the half-kicked q. Compare the sum with the work on moving
point assignments in the averaged mesh potential, adding back the
change in the point diagonal. The difference is the PM contribution to
the remaining energy defect. Infer the short contribution by subtraction
from total particle work on the new runs, retaining reconstruction error.
Report the separate PM transport and gas geometry work for comparison
with the full split.

Use two independent one-CPU, one-thread, 1 GiB REANA controls before
reducing the archived states. Require the signed response on each axis
of a periodic density wave and the decomposition of a finite impulse
into two components to absolute 10⁻¹². Check the inherited energy
identities at 10⁻¹⁴ and PM force cancellation at 2 × 10⁻¹¹.
Use the same clock, point subtraction and raw residuals as the main
comparison. A dominant contribution does not imply a validated remedy.
