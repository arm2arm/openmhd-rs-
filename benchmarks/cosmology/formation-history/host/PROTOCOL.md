# Follow a resolved host when the stellar model starts

30 December 2026 UTC. This is a continuation from a non-radiative
calculation. Sources start at redshift one. This excludes the earlier
cooling, enrichment and star formation history. Keep any absence of
star formation or activation as measured. No threshold changes.

## Selection before the source runs

Use the [collapsing 64³ box](../../gas-box/motion/README.md)
at source `24caf2695`, file `a-0.5000.bin`, SHA-256
`2c06052f2a92e7350a767e565e02210d35fc66601ad74a5db898772a2d4b7e24`.
There are 64³ gas cells and 64³ dark particles at a = 0.5 in
50 comoving Mpc/h with Ωm = 0.308 and Ωb = 0.0482. Use the
original binary64 conserved state, entropy, energy debt, cell sites,
dark particle order and motion. The header records the parent step,
retry and energy integral. Reset source-era time, steps and budgets.
Inspect the input for bounds, finite values, positive gas heat and
masses, the cosmic baryon share and volume closure to 10⁻⁹. No
prior metals or cold-cloud mass may be present.

Measure all [friends-of-friends groups](../groups/README.md)
with the existing periodic 0.2 link and 64-particle cutoff. Choose
the largest by number of dark particles, breaking ties by lowest
dark row. Within that group use the dark row with the smallest
distance to its 40th other member as the seed anchor. Break ties
by lowest row. Require at least 64 dark members and at least 41
associated gas sites. Record exact membership, mass fractions and
peak physical gas density. This initial inspection uses only the
parent. Recompute the final catalogue independently of the seed,
match by largest overlap of original dark rows and check where
the seed landed. Track all groups, births and the integrated budget.

## Paired continuations

Use MPI, periodic 3D moving Voronoi hydrodynamics, γ = 5/3, the
original 128³ TreePM grid, ε = 31.25 comoving kpc/h, θ = 0.3,
h = 0.678, zero UV, G3 cooling and stellar feedback. Use target
stellar mass 0.1 in units of 10¹⁰ solar masses/h, random seed 17,
wind fraction 0.25 and loading 2. Use the existing K08 prescription
with a 245 physical kpc/h aperture at a = 0.5005. The seed takes
mass from the nearby gas even when the stellar mass condition for
accretion is unsatisfied. Record this distinction. Test shared
stepping and short-range particle blocks at η = 0.001 and depth 8.
Save through a = 0.501. Measure populated bins and actual kicks.

Before evolution require separate REANA reader and checkpoint
controls, then a state-only transfer of the parent. Compare each
gas record including both energy tracers and each particle bit
for bit. Check each derived volume to 10⁻⁸ relative, motion, initial
budgets, counts and units. Reject a mismatched input on restart.

After preflight run the shared and adaptive cases on 16 ranks and
a separate adaptive prefix to the seed time on eight ranks. Restart
the prefix on 16 ranks, requiring identical physical tables, clock
decisions and final checkpoint to the unbroken 16-rank case. The
seed event forces a common endpoint. Compare adaptive refinement
at η = 0.00025, depth 8, using the same physical endpoints.
Check for a common matched halo with at least 90% retained dark
members, a seed associated to that group and baryon mass errors
below 10⁻⁹ relative. Report the seed position, gas, dark, stellar
and sink mass, thermal state, global momentum, rates and all
departures. Distinguish timestep differences from MPI effects.

All new controls and evolutions run on REANA. Submit ready cases
concurrently in separate workflows. Use one CPU, one thread and
2 GiB for unit controls, one CPU and 6 GiB for the input catalogue,
one CPU per MPI rank, one thread each, 24 GiB per MPI job. Preserve
failures and stop escalation on a failed prerequisite. No long
galaxy-formation runs depend on this experiment until reviewed.
