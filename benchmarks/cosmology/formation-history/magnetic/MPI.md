# Small MPICH experiment for the stellar field

Frozen before running the boxes. Use the existing [dense wind
fixture](../../wind-mpi/README.md) with 16³ moving gas cells,
16³ dark particles and the two endpoints a = 0.0101 and 0.010101
from a = 0.01. The periodic cube is 50 comoving Mpc/h, binary64,
γ = 5/3, h = 0.678. Gas and field follow the common Courant steps.
Use the same zero-UV source model, target 1e-12, draw key 17,
wind fraction 0.25, deliberately extreme loading 10⁸, and K08 seed
at dark index 4095 and radius 245 kpc/h. Use particle blocks with
η = 6e-14 and depth 8, including live stars and the sink at the
opening of the second interval. Keep the 32³ PM grid and the original
0.125 Mpc/h softening.

* Compare the +z 1e-12 h G seed on one, two and three ranks. Continue
  a one-rank run on one rank and a two-rank run on three. Repeat with
  zero seed and compare with omitted seed as a hydro control.
* Compare the shared and dark-only schedules across ranks for the
  nonzero seed. Check agreement within each schedule separately.
* Try changing seed and clock, omitting the seed, damaging a field
  page and changing a recorded magnetic sample. Each must fail
  collectively before changing the histories or publishing a restart.
* Use one Rayon thread per rank. Check the original source and mass
  budgets at the existing 1e-11 relative tolerance. Check all page
  digests and compare exact physical row bytes in original ID order,
  independent of page boundaries. Compare history values excluding
  wall time, sorted birth records, winds, K08, and magnetic ledgers.
  Report any exact differences separately, including differences
  within the original source budget tolerance. Check for more than
  one occupied gravity bin in the particle control and finite
  divergence measures at nonzero seed.

These tests do not establish the astrophysical accuracy of the feedback
split or convergence of the cosmological solution.
