# Halo identity, shell counts and dense gas from z = 2 to today

**The temperature gap predates the late dark mass deficit.** At the
earliest linked host, z = 2, AREPO already measures 49.1% higher
temperature. At z = 0.2 the two native spheres differ by just four
dark particles, yet AREPO is still 15.7% hotter. At z = 0 AREPO
encloses 247 fewer dark particles. At twice the shared radius it
encloses 15 more. The mass discrepancy is concentrated near the
halo boundary. The gas difference extends to higher redshift and
larger radii.

The [original verdict](../README.md) remains **5/7** with 7.74%
mass and 12.94% temperature differences against 5% and 10%.
Only the unrefined 64³ pair at z = 0 decides. The [first
registration](PROTOCOL.md), [adjacent check](ADJACENT.md),
[twelve paired records](rows.json), [ID lists and shell ledger](adjacent.json)
and [replay instructions](REPLAY.md) cover the analysis below.

## Are the states paired?

All 12 pairs pass the registered adjacency checks. The largest
absolute log-scale-factor difference is 0.002030 at 006, below one
0.005 maximum step. Across the series the largest separation is
1.114% of a neighbouring output gap. Only 002 and 011 coincide to
roundoff. No time interpolation was used. Exact divergence times
between outputs cannot be determined.

The normalized dark Fourier cross product on 2,102 nonzero modes
below a quarter Nyquist stays between 0.999957 and 1. Translating one
box by half a period along x gives −0.07335 to −0.00089. This checks
large-scale phase alignment only. The AREPO gas centroid correction
is recomputed independently at every output. Dark positions need no
such shift.

All IC masses, coordinates, converted velocities and gas internal
energies match exactly by ID. The expected dark-minus-gas site offset
of 0.390625 per axis holds to 7.11 × 10⁻¹⁵ Mpc/h. At output 000
before the first OpenMHD reorder, dark positions match to 0.000881
Mpc/h RMS versus 1.435 with the ID displaced by one row and 24.94
without reordering the AREPO file. Uniform dark mass precludes
recovering IDs from mass after a sort.

## Which host can we follow?

The 3,164 AREPO dark IDs in the final native R200 sphere start at a
periodic mean position (29.109, 38.126, 27.235) in comoving Mpc/h.
Their initial median and 90th-percentile distances from it are 5.817
and 8.598. At z = 0, 3,150 of those IDs belong to one friends-of-friends
group of 4,062. That group ranks **second** by particle count.
Following the largest group at each output would change the object.
The native halo is selected by the original density peak and shrinking
spheres. Starting from the matched group means recovers both final
centres and radii exactly.

I followed the group with the most final IDs at each output and then
checked the largest overlap with each immediately later group while
walking backward. These choices agree from 006 to 011 inclusive.
The table reports actual dark counts. The last column compares the
two independently shrunk centres in comoving kpc/h.

| Output | Target z | AREPO group | Rank | IDs in final sphere | Shared with next group | OpenMHD group | Centre gap |
|---|---:|---:|---:|---:|---:|---:|---:|
| 006 | 2 | 264 | 18 | 264 | 252 | 289 | 39.6 |
| 007 | 1.5 | 413 | 13 | 401 | 374 | 405 | 17.5 |
| 008 | 1 | 849 | 10 | 808 | 809 | 839 | 26.0 |
| 009 | 0.5 | 1,669 | 7 | 1,528 | 1,466 | 2,258 | 56.7 |
| 010 | 0.2 | 3,295 | 1 | 2,560 | 3,179 | 3,265 | 22.8 |
| 011 | 0 | 4,062 | 2 | 3,150 | — | 3,965 | 45.5 |

At 005 (z = 3) the leading group by final contribution has 112
members but shares **zero** with the leading group at 006. The
actual leading contributor to 006 has 81 members, 72 shared.
It falls below 100. The contiguous branch stops there. The 005
sphere remains in rows.json as an independent candidate only.
Earlier outputs have cohort-centred apertures and whole-box measures.
They cannot date the onset in this particular host more closely.

The resolved pairs are mutual nearest periodic group means and all
centre separations are below 9.23% of the smaller R200. The least
secure spatial identification is 009. Its group means are 0.538
Mpc/h apart, compared with 2.514 to the next OpenMHD group. The
bulk peculiar velocity difference is 134 km/s, against 5.8–24.6 km/s
elsewhere along the branch. Its shrinking centres are only 0.057
Mpc/h apart. These are spatial counterparts. OpenMHD did not preserve
dark IDs across its first reorder.

## Mass and heat over time

Differences are AREPO minus OpenMHD relative to OpenMHD. Each line
uses the two native R200 values and a separate common sphere at the
periodic midpoint with the smaller radius R. All times are scheduled
redshifts. Actual outputs and timing differences are in rows.json.

| z | Native mass | Native T | Mass at R | T at R | Mass at 2R | T at 2R |
|---:|---:|---:|---:|---:|---:|---:|
| 2 | −12.79% | +49.13% | −11.32% | +48.54% | −3.08% | +34.51% |
| 1.5 | −8.28% | +28.50% | −7.32% | +28.37% | −1.03% | +13.57% |
| 1 | −9.57% | +38.69% | −5.77% | +36.32% | −2.12% | +23.68% |
| 0.5 | −0.61% | +18.68% | −1.29% | +19.21% | +0.59% | +9.19% |
| 0.2 | −2.14% | +15.71% | −1.63% | +15.25% | −0.33% | +8.97% |
| 0 | −7.74% | +12.94% | −4.12% | +13.11% | −0.28% | +8.93% |

The native mass gap first returns inside 5% at z = 0.5 and exceeds
it again between 010 and 011. Its composition changes. At z = 2 the
common sphere has 3.51% less dark mass but **54.49% less gas** in
AREPO. At z = 0.2 it has 0.64% more dark mass and 14.30% less gas.
By z = 0 dark matter contributes 80.3% of the absolute native mass
difference. Native temperature stays outside 10% at every linked
output. No new gate is inferred at earlier times.

### Same midpoint and R

Pairs give OpenMHD / AREPO. Mass is in 10¹² solar masses/h, temperature
is mass-weighted in million K, and dense means at least 1,000 times
the box mean gas density at that output. Mass includes the boundary
point. Gas temperatures and dense gas shares use the strict interior.

| z | Dark mass | Gas mass | Dense share (%) | All gas T | Dense gas T |
|---:|---:|---:|---:|---:|---:|
| 2 | 5.88 / 5.67 | 1.06 / 0.48 | 30.64 / 0 | 4.78 / 7.10 | 4.97 / — |
| 1.5 | 13.13 / 12.79 | 2.25 / 1.47 | 24.93 / 0 | 7.61 / 9.77 | 7.63 / — |
| 1 | 23.89 / 23.65 | 4.21 / 2.83 | 28.27 / 0 | 6.80 / 9.28 | 6.31 / — |
| 0.5 | 54.83 / 55.31 | 9.38 / 8.07 | 42.96 / 21.42 | 13.38 / 15.95 | 12.03 / 20.16 |
| 0.2 | 75.25 / 75.73 | 13.49 / 11.56 | 54.18 / 34.24 | 13.65 / 15.73 | 14.58 / 22.25 |
| 0 | 114.19 / 110.20 | 18.95 / 17.45 | 55.36 / 44.86 | 15.96 / 18.05 | 14.51 / 19.37 |

The first three rows have only 13, 29 and 50 dense OpenMHD cells
and no dense AREPO cells in R. The missing dense temperature cannot be
treated as zero. Other gas at z = 2 is 4.70 / 7.10 million K. Dense
gas is first seen in both spheres at 009, when the counts are
205 / 296. Its within-bin temperature difference contributes +2.618
million K to the +2.570 million K total at that output. By today it
contributes +2.434 million K, other gas −0.387 and weights +0.045.
These use the midpoint, slightly different from the [two centres at
one radius](../APERTURES.md). Across the whole box dense mass is
first seen at 003 (z = 5) in OpenMHD, 0.0404%, and at 005 (z = 3)
in AREPO, 0.00015%. At 011 the shares are 13.54% and 3.82%.
The sampling is sparse and these are Eulerian comparisons of gas.
No gas cell lineage or causal steering effect can be established.

## The last two outputs

| Dark count difference | 010 | 011 |
|---|---:|---:|
| Native R200 | +4 | −247 |
| Contribution from the two radii | −11 | −74 |
| Contribution from the two centres | +1 | −57 |
| Common midpoint and R | +14 | −116 |
| Shell R to 2R | +4 | +131 |
| Cumulative at 2R | +18 | +15 |

The radius and centre contributions follow the registered order of
changes and sum with the common term to the native gap. In the final
shell the +131 dark particles offset the −116 at R. Gas in the shell
adds 0.476 × 10¹² solar masses/h to AREPO's relative inventory but
leaves it 3.81% lower in gas mass at 2R. Only a small total mass
difference survives at 2R. The signs argue against a missing host
or a uniform mass deficit throughout its surroundings.

OpenMHD native dark counts rise from 2,201 to 3,411 (+1,210).
AREPO rises from 2,205 to 3,164 (+959), retaining 1,956 with 1,208
entrants and 249 exits. Entrants and exits started a median 7.013
and 7.368 comoving Mpc/h from the initial patch centre. The exact
AREPO IDs, IC coordinates and radii in both outputs are in
[adjacent.json](adjacent.json). These are changes of membership
in moving spheres. No individual can be identified as one of the
247 cross-code count difference. The OpenMHD archive cannot resolve
its own entrants and exits or determine how much of that difference
comes from changes of orbital phase.
