# Which dark matter groups share the same initial material?

**At redshift zero, 34 pairs pass the common 64 / 512 mass cut and
share a majority of both groups' material.** The higher 100 / 800 cut
leaves 29 pairs. This measures the ID-bearing **AREPO reference runs**
on the same initial conditions used by OpenMHD. The historical
OpenMHD snapshots lack IDs after sorting.

The [new native OpenMHD pair](native/README.md) preserves ID
companions through z = 10 and a four-rank C3 import. Its comparison
with the first two AREPO outputs is separate from the late-time
reference results below. The [continuation to z = 1.5](native/epoch7/README.md)
matches the same haloes in both codes and measures the remaining
gas-fraction discrepancy.

[![Mass in matched groups and membership discrepancies for 34 reference pairs](evidence/membership.png)](evidence/membership.png)

[Registration](PROTOCOL.md) · [Measurements](evidence/summary.json) ·
[All pairings and unmatched groups](evidence/joined.json) ·
[Reproduce the comparison](REPLAY.md)

## Why matching adds information to a count

Every coarse particle represents eight particular fine particles in
the initial conditions. For each pair, count the fine particles whose
coarse parent lies in the coarse group. Require more than half of
the fine group and more than half of all children of the coarse
group. Count a pair only when both groups meet the same dark mass
floor. No two accepted pairs share a group.

| Minimum members 32³ / 64³ | Eligible groups 32³ / 64³ | Pairs | Unmatched 32³ / 64³ | Shared fine particles | Share of selected dark mass 32³ / 64³ |
| --- | ---: | ---: | ---: | ---: | ---: |
| 64 / 512 | 35 / 38 | 34 | 1 / 4 | 42,800 | 77.77% / 76.45% |
| 100 / 800 | 29 / 30 | 29 | 0 / 1 | 40,258 | 78.89% / 78.67% |

The mass fractions include all eligible groups in each denominator.
The nominal dark mass floors are 1.75996 × 10¹³ and 2.74994 × 10¹³
solar masses/h. Rounding up to the higher of the two exact binary64
mass floors requires 513 and 801 fine members. All selections and
pairings remain unchanged.

At the lower cut the median fraction of children outside their
matched fine group is 21.52%. Among matched fine groups the median
share of interlopers is 21.70%. Of 11,034 interlopers
in matched groups, 10,398 have parents below the coarse mass cut.
The largest missing fraction of any matched pair is 49.44%, near
the strict majority boundary. Similar group counts conceal substantial
disagreement in membership.

## Can we trace the group near the source experiment?

The reference output closest to redshift four has a = 0.20022409446033662
at both resolutions. In each volume select the group containing the
nearest dark particle to the [original OpenMHD position](../../dense/evidence/z4.json).
The separations are 0.08734 and 0.01902 comoving Mpc/h. This selects a
location. The test of common material uses the original IDs alone.

| Reference at a ≈ 0.2 | 32³ | 64³ |
| --- | ---: | ---: |
| Nearest dark ID | 41322 | 274426 |
| Lowest dark ID in the group | 34299 | 274392 |
| Members | 23 | 180 |
| Shared fine particles | 145 of 184 children | 145 of 180 members |
| Initial group members in its main z = 0 destination | 23 of 23 | 180 of 180 |
| Destination ID at z = 0 | 34164 | 272892 |
| Members of the destination | 327 | 2,367 |
| Fraction contributed by the original group | 7.03% | 7.60% |

The shared fractions are 78.80% of the coarse group's children and
80.56% of the fine group. Of the 184 children of the coarse group,
39 lie elsewhere. Of the 180 fine members, 35 have
parents outside that coarse group. Across the entire reference box
both mass cuts still leave **zero eligible groups** on each grid at
this time. The native 64-particle cut admits 15 groups on the fine
grid alone. Keep this early pair outside the resolved roster.

The two later destinations form one of the matched pairs selected
independently by the full z = 0 analysis. They share 1,908 fine
particles. A further 708 children lie outside the fine group and
459 fine members come from elsewhere. At the 64 / 512 cut, 389
of these interlopers come from below-cut coarse groups and 70 from
other eligible ones. Retaining every early ID therefore coexists with
substantial differences in which particles belong to the late groups.
The two epochs do not determine their paths or their merger history.

## What the IDs establish

The [initial test](evidence/initial.json) binds the two original OpenMHD
C2 files to the two unrefined AREPO inputs. All masses, positions and
converted velocities of the dark particles agree exactly at z = 63.
The original conversion assigned dark IDs N+1 through 2N in order
after the initial grouping and spatial sort. At the first analysed
output every dark particle is outside its original file row. At the
second only one and three rows keep their original indices.

The growing-mode estimate identifies a candidate parent on the
coarser initial lattice. We undo the initial species offset and
verify the mass-weighted reduction of the original states. Every
coarse row has exactly eight children. The largest errors are
1.12 × 10⁻¹⁵ in relative mass, 6.67 × 10⁻¹⁵ comoving Mpc/h in
position and 3.45 × 10⁻¹⁵ km/s in canonical velocity. A one-row
shift fails this check. The [full map](evidence/initial.gz) gives
a parent for every grouped fine ID. It cannot recover which raw
128³ input particles formed a given grouped row.

Both searches reproduce all four periodic dark catalogues at a
link of 0.2 initial mean spacings. One uses a periodic tree and
connected components. The other uses a sparse grid and union-find.
The two overlap reductions agree in every entry, including
singletons, and account for all 262,144 fine particles. The
[roster](evidence/joined.json) includes each matched pair and every
unmatched eligible group. A group's lowest ID identifies it at
one epoch only. Tracking across time uses each member's own ID.

## Limits for OpenMHD and for zooms

The archived [OpenMHD comparison](../README.md) remains spatial.
Its z = 4 snapshots had already been sorted without saving IDs.
No AREPO group, destination or ID assignment has been attached
to their evolved rows. A real OpenMHD 16³ sort moves 4,094 rows
and the new reader recovers all 4,096 IDs from its checked companion.
The maximum periodic displacement by ID is 0.0027583 Mpc/h in that
one-step fixture. This validates the identity reader on that fixture.
It supplies no 32³ or 64³ historical memberships.

These reference volumes contain periodic nonradiative gas and dark
matter only, γ = 5/3, h = 0.678, Ωm = 0.308 and Ωb = 0.0482.
Interlopers here measure membership disagreement between two uniform
grids. A zoom needs a separate measured inventory of lower-resolution
tracers by radius and a verified refinement map. The original C2
[5/7 result](../../../../gas-box/arepo/README.md), missing native
material match and C3 convergence limits remain unchanged.

## Verification

Thirteen scientific workflows completed on REANA on 30 December 2026
after a [dependency check](evidence/environment.json). Six independent
[controls](evidence/controls.json) preceded the [five extractions](evidence/extracts.json),
the [membership comparison](evidence/joined-receipt.json) and the
[summary and figure](evidence/summary-receipt.json). Each has an input,
command and output digest. The full parent and component maps are
included for replay. No new simulation or production change was needed.
