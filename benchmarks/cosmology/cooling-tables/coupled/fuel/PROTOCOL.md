# What does hot carbon cooling change in a K08 fuel measurement?

Registered for #547 on 1 January 2027. Use the existing
[hot carbon model](../../MODEL.md) and [central sink](../../../../../docs/galaxy/COSMIC_BLACK_HOLE.md).
Use only generated public rates, zero ionizing UV, one evolving CMB
term and optically thin hot gas. Carbon is fully stripped, with no
line cooling or shielding. This is a uniform control in the supported
temperature and density domain. The test does not model a cold or
multiphase halo.

## Matched expanding gas

Use f64, periodic side 4 comoving Mpc/h, flat background with Ωm = 0.3,
h = 0.678, baryon fraction 0.16 and γ = 5/3. Start gas and dark matter
on uniform staggered lattices at a = 0.25 with zero peculiar velocity.
Use equal initial thermal energies from the direct primordial model
at 45 million K. Hold a carbon tracer Z = 0.015 in all three runs.
Compare direct primordial with passive tracer, tabulated primordial
with passive tracer, and the hot carbon table with live opening Z.
Include density factors 0.95 to 1.05 relative to initial gas density,
41 to 49 million K, z = 2.95 to 3.00 and knots at Z = 0, 0.01 and
0.02 in the live grid. Keep the table and timestep choices independent.
No extrapolation, table selection after viewing results or parameter
changes to any model.

Evolve with the actual G3 solver to a = 0.252 in four or eight equal
scale-factor intervals, at 8³ and 16³ of each species. Use the same
random seed, common clock, no winds, no adaptation. Require positive
thermal energy, zero source retries, stars, SFR and supernova energy,
and positive integrated radiation loss. Check the gas mass, carbon
mass and gas energy including deferred work and the scaled source
transfer within 10⁻⁹ of their opening values. Report the temperature
and proper density ranges of the uniform gas using each model's
energy inversion.

## Conditional fuel measurement

At the final epoch keep the density field and cosmological clock fixed.
Use a copy of the gas with the production standalone K08 source at a
prescribed central position. Supply a controlled external stellar
aperture of mass 1.2 in units of 10¹⁰ solar masses/h, exactly the
activation threshold. This stellar mass only controls eligibility.
It was neither formed in the box nor included in its gravity.
Require a gas-funded 0.002 seed with zero initial heating. Then
apply one 1 Myr active source interval at the same epoch. Compare
with an otherwise identical empty aperture that must stay frozen.
Use the same 40-neighbour gas kernel at both resolutions. The
enclosed volume varies with resolution. Report the density, sound
speed, Bondi and Eddington rates, actual mass growth, heat and
swallowed energy. Retain the hole's kinetic energy in the budget.
These are conditional source measurements. They cannot establish
a self-consistent history of accretion in an evolving halo.

Require a positive active transfer and closure in gas plus sink mass,
carbon and scaled non-gravitational energy within 10⁻⁹ of the initial
gas values. Check the active rate formulas, mass and heat independently
within 10⁻¹⁰ relative. Require zero accretion and heat without a host.
For the matched tabulated primordial control require total loss and
active Bondi rate within 1% of direct. Check the four-to-eight interval
changes against 1% for each model and report spatial differences with
the kernel radius. Keep all failures and do not require a sign for
the carbon response.

Run an initial serial and three-process MPICH pair on the same
16³ live case with four intervals. Require identical budgets, rates
and sink state. If that passes, run the other eleven cases and
additional three-process controls for all three 16³ eight-interval
models. Give each independent case its own REANA workflow with one
thread per process and per numerical library, four CPUs, 6 GiB and
a 900 s limit. Use a separate four-CPU, 16 GiB build. Reduce only
verified results on REANA.
