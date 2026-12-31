# A live accreting central sink with dark gravity substeps

Registered on 30 December 2026 after `1a2685071`, before running this
experiment. Test an integrated, nonmagnetic source path in an expanding
periodic box. The focus is deterministic rank ownership, clock boundaries,
source transfers and rejection. There is no halo selection study or
astrophysical rate target here.

## Fixed inputs

Use the [live seed lattice](../live-k08-mpi/PROTOCOL.md) with 16³ gas
cells and 16³ dark particles, the same binary64 Einstein–de Sitter
background, ideal gas with γ = 5/3, comoving moving Voronoi mesh, 32³
TSC mesh, gravity opening 0.3, initial thermal state, peculiar velocities
and zero-UV thermal G3 recipe. Multiply all lengths by 50, including
the dark displacements and softening. This gives a 50 Mpc/h comoving
cube and softening 0.5 Mpc/h. Keep density fixed. The target stellar
mass is 2 × 10⁻⁴ of the starting mass of one gas cell and the seed
of the birth draws is [17; 32]. Use the last dark index to define a
245 physical kpc/h search radius. Use the existing K08 host threshold
and seed mass without change. Increase the mass in the aperture through
the larger volume and longer first interval. All stars must come from
actual G3 births. No preloaded bulge or hand-set activation.

Start at a = 0.01 and step to 0.0101, 0.010101 and 0.010102. The first
endpoint is the seed epoch. Use the ordinary shared step, the block
step with η = 1 and maximum bin 0, and dark block steps with maximum
bin 8 and η = 2.5 × 10⁻⁵ on the first interval and 2.5 × 10⁻⁹
on the two shorter ones. The change in η follows the squared change
of interval, to exercise fine kicks both before and after the seed.
Use the [dark pair rule](../dark-blocks/PROTOCOL.md). Gas, stars,
the hole and sources synchronize at every outer step. There is one
copy of the hole in the gravity source and in all sums.

## Execution and comparisons

All tests and evolutions run separately on REANA. Submit ready cases
concurrently with one Rayon worker per rank and one numerical library
and harness thread. Preserve failures and use the registered order.

1. Recheck the small serial 4³ K08 box using the shared and bin-zero
   clocks without winds. Check the seed epoch clips a longer requested
   interval, subsequent heating is positive, the ordinary stellar
   checkpoint and gravity are unchanged between the two clock choices,
   and insufficient depth with a live sink leaves the checkpoint intact.
   Request one CPU and 3 GiB. Keep the existing serial hole, stellar and
   source-free clock regression results at `2e7dd9823` separately.
2. With the small control and the earlier MPI source controls passed,
   use one executable and one CPU per MPI rank with 8 GiB per case.
   First run the three clock choices with serial ownership, then repeat
   each with four actual MPI processes. In a separate four-rank mixed
   run reject a rank-dependent accuracy and inadequate depth with a live
   sink, repair and compare the retry with the uninterrupted evolution.
3. Require the exact three endpoints, positive expected SFR and star
   formation, positive gas mass and heat, a gas-funded seed with host
   at or above the activation limit at the first endpoint, no heating
   before activation and positive accretion and heat on both later
   intervals. Check the Bondi/Eddington cap and 0.005 × accreted mass
   × c² heat, with c = 299792.458 km/s. Check total mass, enrichment
   including hole metals, and global canonical momentum against their
   initial values, accounting for the recorded new metals.
4. Require the same records at each endpoint across layouts, using
   the live seed fingerprints including the black hole and forces.
   Use the same 10⁻¹¹ relative criteria for conservation and floating
   reductions, with the original scale for binding differences.
   Compare shared vs bin zero bitwise on each layout. Require more
   than one populated bin, actual fine pair impulses and a change to
   the dark trajectory in the adaptive comparison. Check the existing
   stars and the active sink are kicked and drifted on the outer clock.
   No speed target, performance inference or production qualification.
