# The same dark haloes contain different amounts of gas

**At redshift 1.5, OpenMHD recovers all eight AREPO pairs at the
lower mass cut. All eight have higher associated gas fractions in
OpenMHD at both resolutions.** The median gap falls from 0.467 to
0.202 in units of the cosmic baryon fraction. Changing the gas
position or doubling the search radius leaves the sign unchanged.
The large-scale gas spectra come closer with refinement.

These are two nonradiative OpenMHD continuations and two saved
AREPO snapshots of one 50 comoving Mpc/h periodic volume. Each grid
has as many gas cells as dark particles. The shared gravity clock,
γ = 5/3, thermal floor, Ωm = 0.308, Ωb = 0.0482 and h = 0.678
follow the [earlier trajectories](../PROTOCOL.md). OpenMHD ends at
a = 0.4. AREPO output 007 has a = 0.3993653994771566. The absolute
logarithmic time offset is 0.001588. All differences include this
offset. No time interpolation, magnetic field, cooling, radiation,
stars or black holes enter these runs.

[Registered comparison](PROTOCOL.md) · [Seed position](SEED.md) ·
[Gas protocol](GAS.md) · [Follow-up](APERTURE.md) ·
[Workflow records](evidence/receipts.json) · [Replay](REPLAY.md)

## Which groups correspond?

A pair must share more than half of each group's dark material.
Within a resolution, compare original particle IDs. Between
resolutions, each coarse ID has [eight known children](../../README.md).
A reference pair is recovered only if both groups match their
OpenMHD counterparts and those two groups independently match
each other. Use periodic friends of friends with a link of 0.2
initial mean spacings. Identify a group by its lowest original ID.

| Minimum members 32³ / 64³ | Eligible OpenMHD | Eligible AREPO | OpenMHD pairs | AREPO pairs recovered |
| --- | ---: | ---: | ---: | ---: |
| 64 / 512 | 9 / 9 | 9 / 9 | 8 | 8 of 8 |
| 100 / 800 | 4 / 2 | 2 / 1 | 2 | 1 of 1 |

The exact binary64 mass floors raise the fine cuts to 513 and 801
without changing any selection. At the lower cut, each code leaves
one unmatched group on each grid. The [full membership report](evidence/joint.json)
includes these and the strongest overlaps for unmatched groups.

At the higher cut, the common pair shares 107 IDs between codes
on the coarse grid (115 OpenMHD and 121 AREPO members) and 848
on the fine grid (921 and 939). The fine leaders differ, 265649
and 265623. Matching by leader alone would miss this pair.
Of 920 children of the coarse OpenMHD group, 698 occupy the
fine group. Another 223 fine members come from other parents.

The second OpenMHD pair has 103 and 807 members. Its AREPO
counterparts have 117 and 788. The fine groups share 736 IDs
but the AREPO group misses the 800-member cut.

## Gas and total mass

Assign each gas site to the closest dark particle within one link.
Let F be gas mass divided by associated total mass, divided again by
Ωb/Ωm. Gas cannot connect dark groups. This measures a group
membership fraction, distinct from gas inside a spherical radius.
The [common high-mass pair](evidence/gas-summary.json) illustrates
how similar total masses can hide a large gas difference.

| Grid | OpenMHD F | AREPO F | Relative F difference | Relative total mass difference |
| --- | ---: | ---: | ---: | ---: |
| 32³ | 0.8876 | 0.4134 | +114.73% | +3.23% |
| 64³ | 0.9082 | 0.7583 | +19.78% | +0.77% |

The [sensitivity check](evidence/sensitivity.json) holds all eight
dark pairs fixed and repeats the gas measurement. Each entry is
the median of OpenMHD F minus AREPO F. These are absolute differences
in cosmic units. The smallest individual difference across all four
definitions at both resolutions is +0.123.

| Gas position and radius | 32³ | 64³ |
| --- | ---: | ---: |
| Site, one link | +0.467 | +0.202 |
| Cell centre, one link | +0.511 | +0.209 |
| Site, two links | +0.425 | +0.195 |
| Cell centre, two links | +0.474 | +0.199 |

The [fixed-radius comparison](PROFILES.md) removes this assignment
rule. At 64³ within 200 physical kpc/h the median gas mass ratio
is 1.60 and the dark mass ratio 1.01. Within 800 kpc/h the ratios
are 1.028 and 1.001. The [work experiment](work/README.md)
isolates a strong response to the treatment of gravitational work
on gas moving between cells. Omitting that work fails energy conservation.

## Large-scale power and particle trajectories

The [power comparison](evidence/gas-summary.json) uses the same
128³ cloud-in-cell analysis grid with assignment window correction
on both resolutions. Each entry is OpenMHD divided by AREPO minus
one, in percent. All three measured gas shells move closer to
AREPO at the finer resolution. At the highest k shown, refinement
increases gas power by 6.06% in OpenMHD and 11.79% in AREPO.

| Mean k (h/Mpc) | Gas 32³ / 64³ | Dark 32³ / 64³ | Combined 32³ / 64³ |
| ---: | ---: | ---: | ---: |
| 0.16036 | +1.37 / +0.27 | +0.32 / +0.19 | +0.48 / +0.21 |
| 0.28033 | +3.31 / +0.91 | +0.61 / +0.27 | +1.03 / +0.37 |
| 0.39385 | +8.22 / +2.67 | +1.28 / +0.44 | +2.31 / +0.79 |

RMS displacements include all original IDs and wrap periodically in
comoving Mpc/h. The control shifts the reference IDs cyclically by one.
Canonical velocity is a times peculiar velocity. Connected-pair overlap
counts unordered particle pairs in the same component in both codes
divided by the count in either code, including below-cut groups.

| Grid | RMS displacement | Shifted control | RMS canonical velocity (km/s) | Connected-pair overlap |
| --- | ---: | ---: | ---: | ---: |
| [32³](evidence/same-32.json) | 0.10413 | 3.20919 | 44.65 | 69.99% |
| [64³](evidence/same-64.json) | 0.11712 | 1.82194 | 62.85 | 70.22% |

## Near the earlier seed position

At z = 4 the [32³](evidence/seed-32.json) and [64³](evidence/seed-64.json)
OpenMHD groups nearest the registered position contain 23 and 203 members.
They share 149 of 184 children. The corresponding AREPO groups share
all 23 coarse IDs and 175 fine IDs with OpenMHD. By z = 1.5, 23 and
202 original OpenMHD members reach their respective main destinations,
which contain 104 and 774 members. The [destinations](evidence/follow.json)
qualify at the lower cut only in both codes. Neither new z = 4 file has
the digest of its historical source parent. This comparison cannot
identify the particles of the earlier stellar runs.

## Numerical checks and scope

The same binary at `8f1bc4620` restored each z = 10 checkpoint without
changing the files. Both runs preserved the full ID permutation, positive
gas heat and the final restart and companion bytes at all required checks.
Each used 16 available Rayon workers. Neither repeated a step. Maximum
absolute relative mass and volume errors at the six saved outputs were
5.56 × 10⁻¹⁶ and 2.23 × 10⁻¹⁶ or less. The maximum recorded net momentum
component divided by the sum of momentum norms was 1.951 × 10⁻¹¹.
Heat and signed energy debt below are separate native sums in units of
10¹⁰ solar masses/h times (km/s)² with the a² energy scaling.

| Grid | Step at z = 10 → 1.5 | Continuation seconds | Final heat | Final debt |
| --- | ---: | ---: | ---: | ---: |
| [32³](evidence/native-32.json) | 89 → 519 | 278.28 | 2.20152 × 10⁸ | −6.50817 × 10⁷ |
| [64³](evidence/native-64.json) | 138 → 964 | 2,389.05 | 4.28972 × 10⁸ | −3.29167 × 10⁷ |

All 22 original REANA workflows finished, including [matching controls](evidence/test.json)
and [gas assignment controls](evidence/gas-test.json). No solver code,
defaults or acceptance thresholds changed. This single box and one
common high-mass pair cannot establish population convergence, qualify
C2 or validate C3 feedback.
