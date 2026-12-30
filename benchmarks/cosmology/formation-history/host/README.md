# Starting stellar sources in two cosmological haloes

30 December 2026 UTC · [Redshift one](PROTOCOL.md) · [Host selection](dense/PROTOCOL.md) · [Redshift four](dense/CONTINUATION.md) · [Reproduction](REPLAY.md)

**All three redshift-four clocks produced one stellar particle in
a different halo from the black hole.** They advanced 57.93 Myr after
a conservative transport correction. The original integrator stopped
after 23.09 Myr. In the separate redshift-one experiment no gas
crossed the star formation density threshold at either saved endpoint.
Each start uses a different selected halo in an existing source-free
simulation.

![Periodic sections through two halo cores, coloured by gas density relative to the star formation threshold.](haloes.png)

The panels are slices through the selected dark particles. For each
pixel the nearest generator in the periodic **three-dimensional** box
determines the gas cell. The white points occupy a thin slab. They
are not all the particles in the group. The two groups cannot be
interpreted as a progenitor and descendant from this comparison.

## What was carried into the stellar calculation?

The [original gas box](../../gas-box/motion/README.md) contains
262,144 moving Voronoi cells and 262,144 dark particles in a periodic
cube 50 comoving Mpc/h on a side. We use binary64, γ = 5/3, h = 0.678,
Ωm = 0.308, Ωb = 0.0482, the collapsing mesh motion and a 128³
TreePM grid. Gravity has 31.25 comoving kpc/h softening and opening
angle 0.3. See the [MPI input contract](../../../../docs/galaxy/COSMIC_MPI.md#start-with-an-evolved-halo).

Every gas site, conserved field, entropy and energy correction matched
the original binary row at both starts. Every dark particle matched.
The largest relative volume change was zero. Gas temperature uses the
thermal energy of the cell and excludes deferred gravitational work.
For densities we use the writer's mass and length units. The earlier
[parent catalogue](evidence/parent.json) used a rounded solar mass
for its descriptive peak. This does not change host selection.

Each continuation switches on primordial cooling with the evolving CMB,
zero external UV, stochastic G3 star formation, kinetic fraction 0.25,
wind loading 2 and a single gas-funded K08 seed. The source clock
starts at the transfer. Neither the earlier cooling and enrichment
history nor a magnetic field is present. The [UV background](https://github.com/arm2arm/openmhd-rs-/issues/546)
and [tabulated cooling](https://github.com/arm2arm/openmhd-rs-/issues/547)
are separate C3 requirements.

## Redshift one · 16.239 Myr

The largest friends-of-friends group initially had 1,265 dark
members and 716 associated gas cells. The linking length was 0.2
times the mean dark particle spacing. The [catalogue](../groups/README.md)
was rebuilt independently at the end and matched by the greatest
overlap in dark identities. All three clocks retained 1,244 original
members (98.34%) in a final group of 1,285 dark particles and 735 gas
cells. The group contained the seed. The integrated relative baryon
error stayed below 4.25 × 10⁻¹⁴. The endpoint mass comparison rounded
to zero error for all three clocks. The largest normalized momentum
at the endpoints was 1.07 × 10⁻¹³.

The gas density peaked at 0.532 of the threshold on input and 0.497
at a = 0.501. All three source histories had zero expected and sampled
stellar mass, zero wind launches and zero accretion. Gas supplied a
2 × 10⁷ solar mass/h seed at a = 0.5005. The black hole stayed inactive.
With η = 0.001 it drifted 3.859 comoving kpc/h from its seeding site.

| Short gravity clock | First dark bins, coarse to fine | Dark position RMS difference, comoving pc/h | Gas position RMS difference, comoving pc/h |
| --- | --- | ---: | ---: |
| Shared | One shared step | 1.445 | 0.0003692 |
| η = 0.001 | 230,915 / 27,655 / 3,574 | 0.2076 | 0.00003304 |
| η = 0.00025 | 179,521 / 51,394 / 27,655 / 3,574 | Reference | Reference |

These are differences from a tighter particle clock at the same
resolution and final scale factor. The comparison spans two common
gas intervals. It cannot establish the exact solution or long-term
convergence. The three full runs used 16 ranks each, with one thread
per rank on one node. Timing under concurrent load cannot establish
a speedup.

**The original strict restart failed.** The 8-to-16 rank restart and
the uninterrupted 16-rank run gave identical gas and dark row bytes,
clock decisions, winds, birth records and hole history. Different
addition orders changed two cumulative quantities in the source table
and checkpoint header. The final cooling sums were 10550482.545346407
and 10550482.545346413. The scaled thermal sums differed by about
9.3 × 10⁻¹⁰ in code units. The header change also changes the checksums
on every checkpoint page. The [measurement](evidence/results.json)
keeps the failed identity check separate from the halo and budget
verdicts. [Receipts and solver outputs](evidence/runs.json) cover the
initial transfer, three clocks, prefix and continuation.

**The [four-workflow replay](sums/README.md) passed all six restart
checks.** Summing the source terms before rounding reproduced the
entire checkpoint and every physical table on the 8-to-16 rank
restart. Compared with the original build, the final gas and dark
rows and the halo catalogue stayed unchanged.

## Redshift four · original histories

A search at z = 5, 4 and 3 required at least 64 dark members,
41 associated gas cells and one cell above the physical threshold of
1.080066913079277 × 10⁻²² kg/m³. The [selected host](dense/evidence/z4.json)
had 203 dark members, 116 gas cells and four dense cells. The whole
box had eleven dense cells. Peak density reached 1.461 times the
threshold at the start.

All three original runs accepted six steps through a = 0.202 and
stopped before the requested a = 0.205. The box-wide expected locked
rate first became positive at step five. It fell from 43.39 to
41.93 solar masses per year by the sixth step. Its time average per
comoving Mpc³ was 2.905–2.906 × 10⁻⁵ solar masses per year. No star
particle had been drawn. The gas-funded seed was present without
accretion. There were no wind launches. Each partial integrated
baryon error stayed below 2.88 × 10⁻¹⁴.

The [shared](dense/evidence/z4shared-rejected.json),
[adaptive](dense/evidence/z4adaptive-rejected.json) and
[refined](dense/evidence/z4refined-rejected.json) histories end at
the same physical epoch. An [instrumented shared replay](dense/evidence/trace-rejected.json)
reproduced the six source rows and exposed a metal fraction of
−4.1523 × 10⁻¹² in cell 23983 at step seven. The [transport retry](dense/RETRY.md)
recomputes conservative face exchanges with constant donor fractions
where needed. All [ten controls](dense/evidence/rcontrols.json) passed.
The original runs have no final checkpoint or final halo measurement.

## Redshift four · completed with conservative transport

The [three new histories](dense/evidence/results.json) reached
a = 0.205 in 15 steps on eight MPI ranks. All first six source, wind,
birth and black hole tables match the corresponding original prefixes
byte for byte. Every clock drew one star particle of 10⁹ solar masses/h
from gas cell 23997 at step nine, about 35.78 Myr after transfer.
The [initial catalogue](dense/evidence/z4.json) places that cell in a
group with 82 dark particles. At the endpoint the star belongs to
group 23631 with 81 dark particles, 41 gas cells and a stellar mass
fraction of 0.03019% of the assigned matter.

![Final sections at the coordinates of the stellar particle and black hole in the same adaptive snapshot.](hosts.png)

The selected seed host retained 202 of its original 203 dark
members (99.51%) and ended with 228 dark particles, 132 gas cells,
one seed and zero star particles. No run launched a wind or accreted
gas onto the seed. Fourteen cells in the box ended above the density
threshold. The maximum relative mass imbalance over the three
histories was 5.31 × 10⁻¹⁴. All final baryon sums matched the
input to the precision of the independent summation.

| Clock | Mean expected rate density | Mean sampled rate density | Dark position RMS difference, comoving pc/h |
| --- | ---: | ---: | ---: |
| Shared | 5.29125 × 10⁻⁵ | 6.34809 × 10⁻⁵ | 3.234 |
| η = 0.001 | 5.29159 × 10⁻⁵ | 6.34809 × 10⁻⁵ | 0.869 |
| η = 0.00025 | 5.29167 × 10⁻⁵ | 6.34809 × 10⁻⁵ | Reference |

Rates are solar masses per physical year per comoving Mpc³, averaged
over the entire box and interval. The expected rate excludes prompt
gas return. The sampled rate uses actual birth masses. The adaptive
calculation accumulated an expectation of 8.336 × 10⁸ solar masses/h
and sampled 10⁹ solar masses/h. One birth at a coarse particle mass
cannot establish a population relation, convergence with mass
resolution or the cosmic star formation history.

![Expected stellar formation rate and cumulative expected and sampled mass in the adaptive run.](history.png)

The shared, adaptive and refined calculations took 171, 154 and
245 s respectively in the [MPI records](dense/evidence/runs.json).
The first adaptive step populated three bins with 254,917, 6,690
and 537 dark particles. The tighter clock populated four. Gas still
uses the common Courant limit. These measurements cover a single
shared-memory group.
