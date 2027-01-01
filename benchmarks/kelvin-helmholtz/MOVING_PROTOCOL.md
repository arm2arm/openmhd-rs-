# Moving-mesh extension · frozen before measurement on 1 January 2027

## C · Synchronized hydrodynamics

Use the [Part A](PROTOCOL.md) two-interface initial data, γ, output
times, published reference and definitions of the fit and relative curve
error. Use galaxy-sim Gas with Motion::Flow, no magnetic field, gravity,
floor, cooling or entropy substitution. Start square regular columns,
one generator per column at mid-height, in a fully periodic domain
of height 1/N. Check the extrusion numerically. At each step take
0.3 times the solver Courant estimate, clipped at the next output,
as in the [rotating vortex](../../crates/galaxy-sim/tests/gas.rs).
Use a constant number of moving sites at N = 64, 128 and 256.
Evaluate M on wrapped cell centroids, weighting by current volume
times the exponential as in McNally et al. equations 14–17.

All of the following must hold together.

* All 76 samples at each resolution with positive finite density,
  pressure and M, initial M within 1e-12 of 0.01 and zero added energy.
  Use the same 1e-10 mass, momentum (all three components, scaled by
  initial mass) and total energy limits as A, per unit depth.
* Each saved total volume within 1e-10 relative of the box. Require
  max |vz| ≤ 1e-8 and max vertical site departure ≤ 1e-8 thicknesses.
* Positive growth slopes with relative errors ≤ 15%, 8%, 4% in order
  and strictly decreasing relative curve errors finishing at ≤ 5%.
  This applies the same tolerances one rung coarser than A.
  Keep failures. Do not claim a general validation of moving meshes.

After the ladder, run the digits as an illustration even if a growth
limit fails. Use the same physical data, fixed number of moving sites
and split/merge versions. Use only in-plane splits from the existing
routine. Monitor planarity, budgets and volume with the same limits.
Report a failed run if any of these break. No retuning the growth test.

## D · Individual clocks

Time a small moving zero-field shear problem with mhd-vector-pot before
considering a resolved ladder run. Estimate work at the coarsest C
resolution and t = 1.5 using measured wall seconds per cell per
synchronized interval, allowing for the Courant scaling with resolution.
If a resolved comparison would exceed a 12-hour job, retain the pilot
and cost estimate only. A pilot alone cannot validate a growth rate.
