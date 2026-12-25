# Black holes in galaxies: protocol

Registered on 25 December 2026, before any of the code existed. The model, its sources and the milestones are in
[BLACK_HOLES.md](../../../docs/galaxy/BLACK_HOLES.md).

## Stage 1: parts (BH1 to BH3)

Tests in `crates/galaxy-sim/tests/holes.rs`.

| Test | Limit |
| --- | --- |
| Density, speed of sound and velocity in the kernel, uniform moving gas on irregular cells | 1e-10 |
| Eddington rate for 10⁸ M☉ at ε = 0.1, as a luminosity | within 1% of 1.26 × 10⁴⁶ erg/s (K08 rounds to 1.3) |
| Growth by a factor of 2 in uniform gas, Bondi rate, against M = M₀ / (1 − K M₀ t) | error ≤ 1%, falling with order ≥ 0.9 |
| Growth by a factor of 2 at the Eddington rate, against M = M₀ exp(t/t_E) | error ≤ 1%, falling with order ≥ 0.9 |
| Mass, momentum and metals of gas and holes in a step, two holes that share cells | 1e-12 |
| Energy change of the matter = heat − energy swallowed | 1e-12 |
| No cell loses more than half its mass in a step | exact |
| Holes merge if and only if both conditions hold; mass and momentum | exact rule; 1e-12 |
| Restart; 1 and 4 threads | identical state |
| A run without holes | identical to the program before this change |
| Constant heating of cold uniform gas, 32³ cells: exponent of the shock radius against time | 0.6 ± 0.03 |

## Stage 2: one galaxy (BH4)

The galaxy of [merger-3d](../merger-3d/PROTOCOL.md) for 1 Gyr with a hole at its centre, at levels 1 and 2.
The seed has 10⁷ M☉, 0.1% of the bulge, the ratio that C09 quotes. That is 25 gas cells at level 1 and 100 at level 2.

| Check | Limit |
| --- | --- |
| Limits of merger-3d for one galaxy: radius, height, momentum, metals, mass (now with the hole) | unchanged |
| Rate over the Eddington rate, largest | ≤ 1 |
| Total energy, not explained by cooling, stars, the hole and the floor | ≤ 1% |
| Distance of the hole from the centre of the bulge after 0.1 Gyr | ≤ 0.45 kpc, three softening lengths of level 1 |

Reported without a limit: mass of the hole, star formation with and without it, gas left within 1 and 5 kpc, energy released, change with half the step.

## Stage 3: the merger (BH4)

The merger of merger-3d with a hole in each galaxy, at level 1. It is compared with the finished run without holes. It is a
demonstration without limits. Reported are the time when the holes merge, their final mass, the peak of the star formation and the
gas left at the end.

## What a pass would not show

That α, β or the seed are right, agreement with K08 (a cosmological SPH simulation), convergence of the hole mass, or anything about
magnetic fields, jets or the maintenance mode.
