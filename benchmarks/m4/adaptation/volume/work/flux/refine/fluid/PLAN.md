# Gravity on planes moving with the gas

14 December 2026 UTC · [Gravity #15](https://github.com/arm2arm/openmhd-rs-/issues/15)

Does the residual between gas kick work and the change in particle
potential sampled by the gas persist when the gas chooses the mesh
velocity? Keep the [registered wave](../PLAN.md), binary64, G = a =
μ₀ = 1, ideal gas with γ = 5/3, a periodic unit cube, both spectral
self forces and spectral cross forces. Keep the two [mixed gas
windows](../CLOCKS.md) inside each interval h = H or H/2 through
2H, H = 1/256. The joint checkpoint is at H.

Compare `drift-spectral` to `fluid-spectral` with the `-sub2`
schedule for g4p8, g4p16, g8p8, g8p16 (8³ particles), g8p8d16
and g8p16d16 (16³ particles). The number after g gives the gas side,
the number after p gives the force mesh side. Use the same binary for
all 12 first levels. Start each of the 12 second levels only after
its first level passes. Use four workers and 8 GiB per trajectory
with single-threaded BLAS. First require a clean locked release,
cosmology and driver tests including an 8³ gas, 16³ force case,
a 4³ gas restart, lint and the independent geometry and work checks.

## Independent tests

Both motions start with the same staged velocity (1/8, 0, 0).
For fluid motion, at each hydro synchronization the solver takes
the volume-weighted mean of the gas velocity normal to each plane,
then applies one predictive Lloyd correction limited per axis to
0.1 times the minimum sound speed divided by √3. Recover the first
window of each interval from the opening kick, including the
correction. Check the implied intermediate positions by subtracting
the final window velocity times h/2 from each closing position.
Require a second velocity selection distinguishable from the first,
unequal widths, transverse symmetry, continuous site histories, no
wrap and positive volumes.

Retain the [prior thresholds](../PLAN.md) for all force, magnetic,
clock, restart, entropy and conservation checks. Integrate the CIC
basis over each moving cell between its two Voronoi midplanes.
Require the recorded swept volumes to match the actual face motion.
Independently integrate each swept slab in the average particle
potential. Correct for the change in cell volume when converting a
potential integral into an average. Recover the shape term and the
sum of shape and central swept transport to 1e−12 absolute. Use
the measured endpoint volumes for momentum and density. Compare
the gas work residual, individual source budgets, motion and entropy
under step halving and against each translating control. Report
failed cases and preserve the spectral reference regardless of sign.

This experiment restricts a 3D mesh to a product of moving planes.
No topology changes, cell refinement, expansion, collapse or MPI
scaling are inferred from it.

## Clock correction before any trajectory series

Job 2746 at `3ca4d5e7ea` stopped at construction because the joint
checkpoint wrapper excluded plane motion. Job 2748 at `173643aaba`
accepted the unedited inventory, reached the first closing force at H
and rejected the face count. Retain both failed release gates.

The [existing plane rule](../../../../../../moving-bins/METHOD.md)
uses fine midpoints for **all** faces, which keeps opposing pressure
forces synchronized. The reference to the earlier clock schedule
above applies to the cell bins, synchronization and mixed faces in
both arms. For N cells and two hydro windows require exactly 4N
mixed postings in each arm. At ticks 2 and 4 of each window require
3N and 3N total face postings for the plane solver, 2N and 3N for
translation. Thus a plane run has 12N posts with four per face.
A drift run retains 10N posts, with two on slow pairs and four on
other pairs. The extra posts are transverse. Check that the signed
difference of the two transverse transfers in each direction
vanishes cell by cell within 1e−10 for both arms. Keep every other
limit, the solver and all the original counts for prescribed motion.
