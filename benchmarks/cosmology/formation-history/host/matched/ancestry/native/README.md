# Tracking dark matter across the first two outputs

**Both unrefined OpenMHD boxes retain every original dark matter ID
from z = 63 to z = 10.** After ordinary spatial sorts, only 15 rows
at 32³ and 12 at 64³ still hold their original particle. At the second
output the two codes agree on 47 of 58 distinct linked pairs of IDs on
the fine grid. All groups here have four members or fewer. These runs
establish an identity check ahead of a resolved host comparison.

[Native protocol](PROTOCOL.md) · [MPI import](TRANSFER.md) ·
[Reference target](TARGET.md) · [Follow-up](NEXT.md) ·
[REANA replay and input locations](REPLAY.md)

## Did we compare the same particles?

The [opening map](../evidence/initial.json) binds all 262,144 fine
dark IDs to 32,768 groups of eight children on the original initial
conditions. Both native starts match the corresponding AREPO inputs
in mass, position and converted velocity. Original dark ID equals
N + 1 + row **only at this initial epoch**, for N dark particles
and the grouped, zero-based opening row. These IDs do not identify
the raw pre-grouping particles or gas cells.

The local baseline `35fdafaeb` lacks the #551 carrier. Both trajectories
used the verified `8f1bc4620` Rust release example with `--dark-ids`
and a shared gravity clock. The [build receipt](evidence/build-receipt.json)
records eight Rust tests and the prior MPI sort control. A fresh
[opening check](evidence/origin-receipt.json) reproduced the solver's
16³ companion and rejected four invalid starts. Each larger job then
restored its own z = 63 state for zero steps with both files unchanged
before evolving to a = 1/11. Neither run retried a step.

| Grid | Steps to z = 20 / 10 | Changed dark rows at z = 20 / 10 | Final restart and companion | Evolution seconds |
| --- | ---: | ---: | --- | ---: |
| [32³](evidence/native-32.json) | 56 / 89 | 0 / 32,753 | Both byte-identical to z = 10 | 54.32 |
| [64³](evidence/native-64.json) | 56 / 138 | 0 / 262,132 | Both byte-identical to z = 10 | 520.34 |

The initial sort schedule stayed active. Step 64 lies between saved
epochs on both grids. The fine grid also crosses step 128. Each
`DXID0001` file carries the opening and current native SHA-256 digests,
a complete permutation and a checksum. The [reader](../lineage.py)
verifies all four before arranging evolved dark rows in initial ID
order. None of the four full-file hashes equals that of the corresponding
historical OpenMHD snapshot. Those old snapshots still lack identities.
No position-based assignment was used.

## Comparing the same ID in OpenMHD and AREPO

The runs have 32³ or 64³ dark particles and the same number of gas
cells, a periodic 50 comoving Mpc/h box, γ = 5/3, h = 0.678,
Ωm = 0.308 and Ωb = 0.0482. Use the actual clock of each file.
At native z = 20 and 10 the corresponding AREPO scale factors are
0.04754603184 and 0.09106047215. The absolute natural log differences
are 0.001535 and 0.001664 within the 0.005 limit. No interpolation
was used. These differences therefore include the clock offset.

Each entry below is a three-dimensional RMS over every dark ID.
Distances use the shortest periodic displacement in comoving Mpc/h.
The control cyclically shifts the ordered reference IDs by one place.
Canonical velocities are a times peculiar km/s. Multiply the reference
file velocity by `a^(3/2)` to recover this convention.

| Grid | Native z | Position RMS | Shifted RMS | Velocity RMS |
| --- | ---: | ---: | ---: | ---: |
| [32³](evidence/same-0-32.json) | 20 | 0.00089855 | 2.79582 | 0.02474 |
| [64³](evidence/same-0-64.json) | 20 | 0.00088104 | 1.43483 | 0.02211 |
| [32³](evidence/same-1-32.json) | 10 | 0.00239867 | 2.81311 | 0.08589 |
| [64³](evidence/same-1-64.json) | 10 | 0.00212703 | 1.45070 | 0.08251 |

Two searches agree on every dark component at a friends-of-friends
link of 0.2 initial mean spacings. One uses a periodic tree and the
other a cell list. A connected pair counts two distinct IDs in one
component, including indirect links. Every particle is a singleton at
z = 20 on both grids and at z = 10 on the coarse grid. The corresponding
overlap scores are undefined. At z = 10 on the fine grid,
[OpenMHD](evidence/resolution-native-1.json) has 94 particles in
non-singleton groups, [AREPO](evidence/resolution-ref-1.json) has 86.
The two codes share 47 connected pairs, with seven additional pairs in
OpenMHD and four in AREPO. The shared fraction is 81.03%. Both mass
selections remain empty. There is no measured native host agreement yet.

## Physical limits

Both native runs used `gas-collapsing` with C2's nonradiative gas,
entropy safeguard and stored deferred work throughout. The explicit
thermal floor values were zero. The [energy audit](debt/README.md)
explains the signed tracer and when to use it. The relative mass
and volume errors of saved states stay below 4 × 10⁻¹⁶. The maximum
net momentum divided by the summed momentum magnitudes in the logs
is 1.951 × 10⁻¹¹. Internal energy stays positive. The signed debt
has greater magnitude than the recovered thermal energy on both
grids at both outputs. Values below sum each binary64 cell's
conserved energy less kinetic energy and the separate debt tracer
in the native comoving energy units.

| Grid | Thermal energy at z = 20 / 10 | Energy debt at z = 20 / 10 |
| --- | ---: | ---: |
| 32³ | 13,306 / 84,166 | −22,366 / −165,114 |
| 64³ | 9,343 / 71,800 | −15,658 / −124,046 |

Positive gas states alone cannot validate cold gas or shock heating.
The [shock discrepancies](../../../../../gas-box/shock/STACKS.md)
and [5/7 C2 result](../../../../../gas-box/arepo/README.md)
remain. The original 64³ halo mass and temperature discrepancies
are 7.7% and 12.9% against limits of 5% and 10%. No cuts changed.

## What crosses the C3 boundary?

The verified MPI `acc862ae9` driver imported the real sorted z = 10
parents over four ranks with one Rayon worker per rank. Each
[32³](evidence/source-32.json) and [64³](evidence/source-64.json)
checkpoint has the same clock, zero source steps and an empty ledger.
The saved dark matter columns were byte-identical in their original
order. Gas site coordinates, masses, energies, momenta and four tracers
were equal in binary64, and the maximum relative volume change was
zero. MPI import took 2.24 and 15.92 seconds respectively.

The [independent observer](transfer.py) checked every page digest,
the exact C2 origin and the companion. Missing and altered companions
were rejected. Applied to the imported rows, the original permutation
reproduced the C2 phase and group label digests. The driver itself
does not consume or store that companion. A later C3 checkpoint will
need its own verified order after any sort or restart.

The import used `stars-zero-uv` at a = 1/11 and ended at precisely
that same a. There is no prior source history or high-redshift UV
extrapolation. These jobs exercise neither radiative cooling nor
star formation, winds, magnetic fields or black holes. In particular
this is separate from the [dense C3 experiment](../../../dense/PROTOCOL.md)
and any evolving UV scenario.

## When can the reference support a common sample?

Use both the original 64 / 512 and 100 / 800 dark member cuts. The
higher exact binary64 mass floor requires 513 and 801 fine particles.
Within each selection, match only if the common children exceed half
of both the coarse group's children and the fine group's members.
Every mass ledger still counts all 262,144 fine particles.

The [005 output](evidence/target-5.json) at a = 0.250339 has no
eligible group on either grid. At [006](evidence/target-6.json),
a = 0.332657, all five eligible groups on each grid match at the
lower cut. The matches share 2,395 children. Another 501 children
of selected coarse parents lie outside the fine selection and
749 fine members have below-cut coarse parents. Each pair's two
leading destinations are also a reciprocal match at z = 0.

The higher cut leaves a single 805-member fine group and no coarse
group at 006. Under the lower cut, 598 of its members have parents
in an 86-particle coarse group. Its remaining 207 members come from
below-cut parents. This is why a count on the fine grid alone cannot
set the paired target. **Neither 005 nor 006 passes the registered
two-cut selection.**

**The next saved pair, [007](evidence/target-7.json) at
a = 0.3993654, supports both mass cuts.** It is the first of these
three reference outputs with that property. Using the exact mass floor
gives the same selections.

| 007 dark member cut | Eligible 32³ / 64³ | Matched pairs | Shared fine members | Unmatched 32³ / 64³ |
| --- | ---: | ---: | ---: | ---: |
| 64 / 512 | 9 / 9 | 8 | 4,365 | 1 / 1 |
| 100 / 800 | 2 / 1 | 1 | 737 | 1 / 0 |

At the higher cut, leaders 33207 and 265623 identify groups of 121
and 939 members. They share 737 children. A further 231 children
lie outside the fine group and 202 of its members have other parents.
The other eligible coarse group contains 117 members. Its partner
at the lower cut has only 788. A single high-mass pair is a first
comparison target, too small for a population convergence result.

## Continuation to the first shared high-mass target

On 1 January 2027 the [two continuations to a = 0.4](epoch7/README.md)
recovered all eight lower-cut reference pairs and the one higher-cut
pair. The associated gas fractions remain higher in OpenMHD for all
eight at both resolutions. The estimates below describe the earlier
planning stage.

## Cost to reach the next target

The original plan chose the native a = 0.4 output for comparison with 007.
Use the checked z = 10 restart pairs, original opening files and
motion marker with the same executable and `--dark-ids`. Preserve
all intervening outputs. The two unrefined C2 jobs requested 24 and
48 CPUs respectively. Both workers exposed 16 and each driver capped
Rayon at 16 threads. Measured wall times per step were 0.6104 and
3.7706 seconds. Multiplying by the previous trajectories' step counts
gives the projections below. Times exclude queueing, restart setup,
transfers, analysis and any additional costs as clustering grows.

| Native target | 32³ / 64³ historical steps | Projected seconds from z = 63 | Projected seconds remaining from z = 10 |
| --- | ---: | ---: | ---: |
| z = 4 | 237 / 446 | 145 / 1,682 | 90 / 1,161 |
| z = 2 | 432 / 808 | 264 / 3,047 | 209 / 2,526 |
| a = 0.4 | 519 / 965 | 317 / 3,639 | 262 / 3,118 |
| z = 0 | 1,029 / 1,906 | 628 / 7,187 | 574 / 6,666 |

The [32³](evidence/cost-32.json), [64³](evidence/cost-64.json)
and [007](evidence/target-7.json) reports give the historical times
and the arithmetic used for each estimate. The a = 0.4 comparison
looks feasible in two independent jobs with a larger time allocation
than this experiment. The extension ran separately on 1 January. These estimates
apply only to the nonradiative C2 runs. They do not predict the cost
of C3 source physics or a distributed evolution.

## Verification

Thirty independent workflows completed on REANA on 30 December
2026. They comprised three controls, two native trajectories, four
early AREPO snapshots, two cost reports, four same-grid and four
cross-grid comparisons, two MPI imports, six further AREPO readings
and three target comparisons. Command and input digests, workflow
specifications and progress hashes were checked for all thirty.
The [replay record](REPLAY.md) includes one rejected partial download
and its recovery under the original workflow ID. The earlier solver
builds and focused tests were reused. No new full Rust workspace
test was run. No production code, defaults or thresholds changed.
