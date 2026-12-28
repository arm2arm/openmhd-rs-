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
