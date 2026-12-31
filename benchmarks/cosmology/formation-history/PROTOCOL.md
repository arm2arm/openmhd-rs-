# Comoving formation and accretion histories

30 December 2026 UTC. This is a measurement tool for C3. Use
existing short [cold](../source-catalogue/README.md) and
[manufactured dense](../wind-mpi/owners/README.md) histories to
verify the calculation. Neither case gives a scientific prediction
for the cosmic history of star formation.

Read complete native TSV histories from the zero-UV box. The length
L is in comoving Mpc/h, and mass is in 10¹⁰ solar masses/h. Use the
given h, a physical Julian year of 31,557,600 s and the comoving
volume (L/h)³. Report the gross rate of formation, expected mass
locked into long-lived stars and actual sampled stellar mass separately.
Use an interval's elapsed physical time, including on adaptive steps.
The integrated mean must equal total transferred mass divided by
the full physical duration and volume. Account for prompt returns.
Count a black hole's gas-funded seed separately from accretion.
Account for the remaining gas and formed stars, in addition to the
hole, at every step. Report the first inventory as the conservation
reference unless initial baryon mass is specified independently.

Require positive times, finite inputs, complete ordered step coverage,
consistent a and redshift, matching sink clocks, complete stellar IDs
and masses from all birth files, the existing SFR field and cumulative
ledgers. Retain the [10⁻¹¹ relative material tolerance](../source-driver-mpi/audit.py)
on the associated cumulative scale. Check the original 50 Mpc/h boxes
with h = 0.678 and Ωb = 0.0482 against their analytic baryon inventory.
Compare one and three cold ranks, four and eight dense ranks and the
4 → 8 restart at 32³. Also compare the native eight-rank 16³ history.
Keep the lattice sizes separate. Do not rank resolutions by agreement
of these imposed rates.

Run independent synthetic controls on REANA, one CPU, one thread and
1 GiB per control. Verify units, uneven intervals, prompt return and
sampling, rank changes, seeding, empty histories and refusal of missing,
nonfinite or inconsistent records. On success reduce the archived runs
without rerunning their dynamics. Retain provenance and replay commands.
