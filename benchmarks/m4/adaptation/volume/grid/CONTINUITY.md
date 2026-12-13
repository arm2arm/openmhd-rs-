# Gravity work and mass transport on the same force grid

13 December 2026 UTC · Follow-up to the [work partition](PLAN.md)

The first nnewl2 comparison put most of the residual in the gas at
rest. Recheck that inference independently on the two 27-cell
[changing-contact paths](../CONTACT.md) with live particles, and on
the 64-cell unboosted runs with and without edits. Compare both
stored platforms. Use the actual force law of each trajectory,
the matching deposited potential with **only the dark matter
diagonal removed**, and the existing binary64 units and boundaries.

For each species let M be its mass on the PM grid and J its momentum
on the same nodes. Use the gas assignment and point CIC for the
respective species. At the opening kick add half its impulse to the
initial momentum for the work integral. At closing subtract half its
impulse from the final momentum. Keep the two endpoint masses and
weights distinct. With H the gravity step and g = −Dφ the acceleration
on the grid, the integrated work is

    H (J₀ · g₀ + J₁ · g₁) / 2.

D uses the same periodic Fourier symbols as the spectral solver, with
each Nyquist derivative set to zero. Since D is skew-adjoint, the
sum of the work and the species' share of the potential change is

    φ̄ · (ΔM + H div J̄) + H ΔJ · Δg / 4.

Bars denote endpoint means. Subtract the particle diagonal change
from the particle share separately. The first term measures the
potential-weighted difference between actual deposition changes
and the spectral divergence of the kick momenta. It includes all
fluid, assignment and time errors in that difference. The second
term is the endpoint covariance. It cannot isolate all time errors.

Check the aggregate and species work against the original particle
kinetic and gas total energy changes. Require the continuity identity
and the earlier partition including edits to reconstruct ΔE within
1e−10 in code units. Report the first term by modes with and without
a Nyquist component, counting each mode once. Use direct real-space
products as well as a Fourier sum. Check the two platform results to
1e−10. These identities diagnose existing runs. They change no
trajectory and impose no acceptance threshold on the residual.
