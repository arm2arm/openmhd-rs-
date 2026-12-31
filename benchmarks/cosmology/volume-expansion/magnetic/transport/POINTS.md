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

## Split the two matter sources

Registered after the total [PM replay](points.json) at 5d1910918 showed
a nonzero particle residual, before computing the two source terms.
Retain the same particle targets. Deposit gas only and points only
on the same periodic grid. Gather their spectral accelerations
separately, using the same mean momentum from the actual total
impulse for each component. Use the independent assignment work on
the point stencils in the two separate mean potentials. Add back
the diagonal only in the point-source calculation. Require this
point-source result to agree with the difference of distinct-particle
PM binding between endpoints and the two terms together to recover
the earlier work and residual to 10⁻¹⁴ absolute. Retain both signed
contributions. No evolution or solver change.

Use separate one-CPU, one-thread, 1 GiB REANA controls for a single
periodic particle crossing a seam with its full diagonal removed
and for cross work in a known sinusoidal density as the particle moves
from a potential minimum to a maximum. Require both at 10⁻¹² absolute
before replay. This separates the sources in the binding change.
It does not establish a conservative spatial force derivative.
