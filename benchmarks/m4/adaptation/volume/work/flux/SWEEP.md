# Follow-up on the motion term

14 December 2026 UTC · [First measurements](README.md) · [Initial plan](PLAN.md)

The first twelve smooth controls showed a residual from translation.
This follow-up uses their frozen outputs. Its checks are separate
from the original decision to allow refinement.

1. For a face between i and j moving along +x by δ, integrate the
   trilinear CIC potential through the swept volume. Use the mean
   nodal particle potential and mean cell densities of the step.
   Compute the shape work from the sum of swept volumes times
   (ρᵢ − ρⱼ) times the mean potential in each slab. Independently
   recover the motion term by subtracting the same sum evaluated at
   R of the two-time mean cell potentials. On this periodic regular
   mesh this follows by shifting the symmetric face stencil in the
   sum. It need not hold for irregular cells. Compare **each step**
   with the recorded shape and motion terms to 1e−12 absolute error.
2. At the initial instant take the derivative for positive translation
   at speed 1/8. Keep the same sinusoidal cell-average gas density
   and sample the exact cosine potential at force nodes. The
   piecewise-linear interpolant between successive nodes represents
   CIC. Integrate across every force-node break before averaging on
   gas cells. Compare 4, 8, 16 and 32 gas cells along x with each of
   4, 8, 16 and 32 force nodes. Include exact continuum cell integrals
   for comparison. The y and z area is one. Check against periodic
   trigonometric identities on matched and continuum grids to 1e−12.
   Keep the signs and record the full matrix. This is a static
   quadrature experiment. No force or time integrator changes.

Stop on a failed identity. Report any mismatch before interpreting
the resolution trends. These checks do not qualify a correction.
