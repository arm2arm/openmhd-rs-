# Two-node shared-clock pilot

Use the serial implementation inside the MPI binary as the field
reference. Keep this release distinct from the first REANA serial
campaign. Run all three new unit controls before any Slurm evolution.
A calculation partitions the two new Heun face sweeps by weighted
Peano–Hilbert keys and gives each reciprocal tree task to one rank.
The periodic mesh calculation and energy diagnostic run on rank zero.
Use a collective sum for partial accelerations, potentials and counts.
The tree, particle, cell and geometry inventories are still replicated.
The kicks also refresh the hydrodynamic rates locally.

Use the offset 8³ + 8³ experiment at 32³ PM and eight steps.
Verify serial against 2 and 4 ranks with a 2 → 4 restart before
using both nodes at full width. Require a common native digest between
ranks in each run, exact ID, mass inventory, integer step and clock
agreement across layouts. Compare every conserved gas component in
units of the reference cell mass, each canonical particle momentum
and each periodic minimum-image position component in box units.
Require the maximum difference in each comparison below 10⁻¹⁰.
A layout change can alter the last bits of the reciprocal force sum.
Require exactly six face rows per gas cell per step across ranks and
the serial covered-pair and accepted-group counts at every output.
Check affinity, positive states, CFL, mass and total momentum.

If these checks pass, compare 96 × 1 against 8 × 12 and a restart
from 96 ranks on 8 ranks. Use an expanding test only if its serial
comparison passes first. Report elapsed time and work on each rank.
A small parity comparison cannot establish production scaling.
