# The field in a settled disc

**Registered 28 December 2026 before the first run on this mesh.** The owner decided
to let the gas settle before the field is added and to rebuild the mesh for the settled disc.
[The earlier mesh](MOVED.md) had 5 pc layers for a gas disc that swells within
1 Myr.

## How the gas settles

The nonmagnetic [fivefold pair](../FIVEFOLD.md) starts from the same model and has
101 saved states up to 500 Myr. The table gives the height below which half of the gas
lies, in pc, for |z| < 1.5 kpc.

| Model | Radius (kpc) | 0 | 5 Myr | 20 Myr | 50 Myr | 100 Myr | 200 Myr | 500 Myr |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Thermal | 0–1 | 21 | 116 | 117 | 132 | 129 | 136 | 122 |
| Thermal | 2–3 | 39 | 107 | 210 | 161 | 160 | 170 | 151 |
| Thermal | 5–7 | 83 | 133 | 319 | 187 | 184 | 182 | 189 |
| Kinetic | 0–1 | 21 | 127 | 148 | 165 | 178 | 191 | 167 |
| Kinetic | 2–3 | 39 | 116 | 282 | 239 | 214 | 253 | 230 |
| Kinetic | 5–7 | 83 | 139 | 416 | 222 | 211 | 244 | 301 |

The disc puffs up at once and overshoots until about 20 Myr. At 50, 200 and 500 Myr the rings
in the table stay within about 45% of their height at 100 Myr.
**The field enters at 100 Myr.** Each feedback model continues from its own state, so the
two no longer share the same bytes at the start of the field. The unmagnetized control of
each model has to use the same refined state.

## The field

The first registered field had H = 0.6 kpc. It failed because the magnetic pressure
reached 2.62 times the gas pressure in the thin gas above the unsettled disc.
In the settled states the largest ratio is 0.0007 (thermal) and 0.0003 (kinetic). The
field returns to **R = 9 kpc, H = 0.6 kpc and a peak of 0.1 μG**.

**Corrected before any field result, 28 December 2026.** The first submission
(`e720dd0a7`) put the field at the middle of the box. After 100 Myr the gas disc lies 106 pc
above it, moves up at 0.8–0.9 km/s, and has gas half-heights of 130–210 pc. That submission was
cancelled while its cells were still splitting. Now the mean place and velocity of the gas
with r < 9 kpc and |z| < 1.5 kpc are subtracted from all matter first. The bulge sits
about 41 pc from the gas centre in the plane. It is not moved separately. The box walls are
unchanged. The region of small cells does not follow the disc if it drifts again.

**Second correction, 28 December 2026.** In the runs of `868d002e5` the first step was told to
end at 5 Myr of absolute time instead of 105 Myr. It moved stars and dark matter backwards by
95 Myr and left the gas where it was. Those runs were cancelled. Every check after the
first one is void. `System::step` now refuses an end in the past. The check before any
step is not affected: with at most 48 pc the thermal state has a peak of 0.0996 μG, a vector
error of 7.4% and passes every limit.

## The mesh

`System::finest` sets the largest volume of a cell inside the ellipsoid of the field.
Larger cells split. A cell merges only if it is smaller than an eighth of the limit that
holds for it and its neighbours. The rules for mass and for the ratio of neighbours stay
as they are. At the start, cells split without merging until none is too large. From
`settled` runs after `868d002e5` on, at most one cell in 100,000 may be left for the next steps,
and the refined state is saved. Contents
are divided by volume, so mass, momentum and energy stay the same. Later the rule acts at
every step, together with merging. The present steering (`Motion::Flow`) moves the sites.

The [patch test](PATCH.md) scaled to H = 0.6 kpc gives a vector error of 11.1% on an
irregular mesh of 48 pc. No size between 24 and 48 pc was tested.

## Runs and limits

`settled_thermal` and `settled_kinetic` refine the state at 100 Myr to at most 48 pc or at
most 40 pc, the cube root of the volume, and follow it for 5 Myr with gravity, cooling, star
formation, feedback, splitting and merging. The magnetic field does not evolve. The initial
potential is put on the mesh at the start and at every fourth step.
The [limits of frame zero](LAYERED_FRAME.md#measurements) and the
fit with two rings of neighbours are unchanged. The total mass has to stay the same to
10⁻¹¹.

**A size passes if every check passes in both models. The coarsest passing size is used
next.** If neither passes, the errors are located before any further run.

Known gaps: 5 Myr is short against a rotation. Leakage into the atmosphere counts
only gas without metals, and little of that is left near a settled disc, so it
says less than before. Stars form with at most half the mass of their cell, so small
cells make lighter star particles than in the original pair.

## A trial with 100 pc cells, 28 December 2026

This size was never meant to pass and is no part of the decision above. It takes seven
minutes and showed that the whole procedure works at `988604dd7`
([thermal-100.txt](settled/thermal-100.txt)). Over 5 Myr no fit failed and no cell
broke a limit on shape. The gas mass and half-heights stayed steady.
The vector error went from 25.1% to 27.5%.

The largest cell in the region of the field grew from 127 to 301 pc although its limit is 100 pc.
A cell splits only if no neighbour splits or merges in the same step, and a large cell
has many neighbours. After this trial the rule was changed: the cells that exceed the
limit most now split first, before any merge. The 48 pc runs of `988604dd7` were already going and
keep the old order.

The same trial with the new order at `4422e9b80`
([thermal-100-largest-first.txt](settled/thermal-100-largest-first.txt)) helps only at the start:

| Order | Largest cell, start → 5 Myr (pc) | Vector error, start → 5 Myr | Cells at 5 Myr |
| --- | --- | --- | ---: |
| By position | 127 → 301 | 25.1% → 27.5% | 384,863 |
| Largest first | 101 → 251 | 26.2% → 27.5% | 371,742 |

From the second check on, the largest cell always lies within 0.6 kpc of the axis and 555–599 pc
from the plane, at the edge of the region. Large cells from above the disc
enter there, where the field is nearly zero. The order was not the main cause.

## Cells of 48 pc, 28 December 2026

Run at `988604dd7`, with cells split by position ([thermal-48.txt](settled/thermal-48.txt)).
**The thermal run reached 5 Myr and does not pass.** The first eight checks pass, the last four fail.

| Time (Myr) | Cells | Mean / largest (pc) | Peak (μG) | Magnetic / gas pressure | Vector error | Failed fits | Pass |
| ---: | ---: | --- | ---: | ---: | ---: | ---: | --- |
| 0 | 2,657,932 | 43.7 / 62 | 0.0996 | 0.0003 | 7.4% | 0 | yes |
| 0.84 | 2,677,766 | 43.4 / 84 | 0.0996 | 0.0020 | 7.4% | 0 | yes |
| 1.54 | 2,717,822 | 43.1 / 108 | 0.0997 | 0.0016 | 7.7% | 0 | yes |
| 2.10 | 2,761,382 | 42.7 / 129 | 0.0997 | 0.0019 | 8.0% | 0 | yes |
| 2.58 | 2,804,288 | 42.3 / 165 | 0.0997 | 0.0019 | 8.3% | 0 | yes |
| 2.98 | 2,841,954 | 42.0 / 182 | 0.0997 | 0.0023 | 8.6% | 0 | yes |
| 3.36 | 2,875,209 | 41.7 / 204 | 0.0997 | 0.0021 | 9.1% | 0 | yes |
| 3.71 | 2,905,775 | 41.4 / 230 | 0.0997 | 0.0028 | 9.5% | 0 | yes |
| 4.06 | 2,935,232 | 41.2 / 254 | 0.0997 | 0.0028 | 9.99% | 3 | **no** |
| 4.40 | 2,964,173 | 41.0 / 263 | 0.0997 | 0.0042 | 10.5% | 19 | **no** |
| 4.72 | 2,992,651 | 40.7 / 249 | 0.0997 | 0.0054 | 10.8% | 34 | **no** |
| 5.00 | 3,020,672 | 40.6 / 273 | 0.0997 | 0.0060 | 11.0% | 31 | **no** |

Every failed fit has more than 256 neighbours. The energy ratio stays between 0.966 and 0.982,
the divergence below 0.045, and the mass to 5·10⁻¹⁵.

**The kinetic run also reached 5 Myr and does not pass** ([kinetic-48.txt](settled/kinetic-48.txt)).
Its vector error falls, but in five of the last six checks one to five fits have more than 256 neighbours.

| Time (Myr) | Cells | Mean / largest (pc) | Peak (μG) | Magnetic / gas pressure | Vector error | Failed fits | Pass |
| ---: | ---: | --- | ---: | ---: | ---: | ---: | --- |
| 0.00 | 2,658,917 | 43.7 / 62 | 0.0997 | 0.0003 | 7.4% | 0 | yes |
| 0.55 | 2,677,843 | 43.6 / 69 | 0.0997 | 0.0004 | 7.3% | 0 | yes |
| 1.12 | 2,718,937 | 43.5 / 90 | 0.0997 | 0.0005 | 7.2% | 0 | yes |
| 1.70 | 2,763,923 | 43.2 / 102 | 0.0997 | 0.0008 | 7.1% | 0 | yes |
| 2.18 | 2,804,545 | 43.0 / 123 | 0.0997 | 0.0011 | 7.0% | 0 | yes |
| 2.63 | 2,839,976 | 42.8 / 139 | 0.0997 | 0.0020 | 6.9% | 0 | yes |
| 3.09 | 2,871,591 | 42.6 / 156 | 0.0997 | 0.0017 | 6.9% | 0 | yes |
| 3.45 | 2,900,715 | 42.4 / 145 | 0.0997 | 0.0025 | 6.9% | 2 | **no** |
| 3.77 | 2,928,041 | 42.3 / 166 | 0.0997 | 0.0018 | 6.9% | 0 | yes |
| 4.08 | 2,953,484 | 42.1 / 165 | 0.0997 | 0.0038 | 6.8% | 1 | **no** |
| 4.41 | 2,978,156 | 42.0 / 134 | 0.0997 | 0.0029 | 6.8% | 2 | **no** |
| 4.71 | 3,002,603 | 41.8 / 154 | 0.0997 | 0.0022 | 6.7% | 5 | **no** |
| 5.00 | 3,026,469 | 41.7 / 138 | 0.0997 | 0.0113 | 6.7% | 5 | **no** |

So 48 pc does not pass in either model.

### Where the error is

`settled_where` at `1c9bbcaf9` reads the saved states and takes no step
([where-48.txt](settled/where-48.txt)). It uses every fifth cell within 0.9 kpc of the plane.

| Part of the vector error, thermal | Start | 5 Myr |
| --- | ---: | ---: |
| Within 3 kpc of the axis | 1.2% | 3.8% |
| Farther out | 6.2% | 6.2% |

All of the growth is within 3 kpc of the axis. All 31 failed fits lie within 1.51 kpc of the axis and 0.38–0.80 kpc
from the plane, in cells of 122–367 pc that move towards the plane with 157–218 km/s. This is gas
that falls back onto the disc. It crosses 0.1 kpc in half a million years and
arrives in cells far above the limit, which need several rounds to split. Each touches many
small cells, and its fit reaches from outside into the field.

### The change

The limit no longer ends at the edge of the region. Outside, the largest size grows by 0.25 pc
per pc of distance (`Finest::growth`), so a cell 1 kpc away may have 298 pc and has split
before it arrives. Inside, the limit is the same. The limits of the checks and the
rule for the decision do not change. Both sizes run again in both models from the unrefined states at
100 Myr. The results above stay as they are.

The trial with 100 pc cells, again never meant to pass, at `5626b0726`
([thermal-100-graded.txt](settled/thermal-100-graded.txt)):

| Outside the region | Largest cell, start → 5 Myr (pc) | Vector error, start → 5 Myr | Cells at 5 Myr |
| --- | --- | --- | ---: |
| No limit, largest first | 101 → 251 | 26.2% → 27.5% | 371,742 |
| Limit grows with distance | 100 → 217 | 21.9% → 20.8% | 760,684 |

The error no longer rises. Cells above the limit still arrive near the axis, so the change makes
the problem smaller and does not remove it. It costs twice the cells at this size.
