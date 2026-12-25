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

## Amendments

**1. Finer bubble (25 December 2026).** Registered while the 32³ bubble was still running, at t = 0.225 of 0.35. Its radii so far
give an exponent near 0.55, outside the limit of 0.6 ± 0.03. They lie 0.014 to 0.018 beyond the exact radius
0.88 (Ė t³/ρ)^(1/5) of Weaver et al. (1977) for t ≥ 0.075, about half a cell. The limit for 32³ stays, and the run counts as it ends. If the smeared
front is the reason, a finer mesh must remove it. Added test, not yet run:

| Test | Limit |
| --- | --- |
| The same bubble on 64³ cells: exponent | 0.6 ± 0.03 |
| Largest distance from the exact radius, 64³ against 32³ | ≤ 0.6 times |

**2. Cooling above 10⁸ K (25 December 2026).** The first galaxy with a hole left 44,697 cell steps without cooling in 20 million years, because
the rates end at 10⁸ K. The galaxy program now continues free–free emission up to 10¹⁰ K, with the relativistic growth of
Rybicki & Lightman (1979). Nothing changes below 10⁸ K. Cell steps that the model still refuses are reported.

**3. Faster bubble (25 December 2026).** No limit and no physics changed. The 64³ bubble needed 65 minutes for its first radius and would
not have finished within a day. About three quarters of that time went into gravity, which has a constant of 10⁻¹⁵ in this test and moves
nothing. Its softening of 0.1 made most pairs direct sums, and it ran in 8 lanes only. The bubble now uses a softening of 10⁻³
and 96 lanes, and it continues from its last state in a new job. Both meshes run again with these settings. The
stopped run had reached the radius 0.1048 at t = 0.025, before the fitted interval. The failed 32³ result of the first run stays on record.

**4. Steady source for the bubble (25 December 2026).** No limit and no physics changed. The hole swallows gas while it heats, and this gas
takes its own heat along. The exact radius assumes a constant supply of energy. In the 64³ run the swallowed gas had carried away
0.0495 of the 0.1307 supplied by t = 0.1307, and in the last 200 steps it took 1.3 times the supply. In the finished 32³ run it was 0.0435 of
0.3250. The test gave the hole a yield of 4.6 × 10⁵ per unit of mass, which the thin gas around it reaches. In a galaxy the yield is
4.5 × 10⁸ (km/s)². There the swallowed gas took 0.004% of the heat in the first 10 million years. The test now takes a yield 1000 times larger, so the same heat needs
1000 times less gas, and it requires that the swallowed energy stays below 1% of the supply. Both meshes run again.

Known when this was registered: the old 64³ radii up to t = 0.125 (0.1048, 0.1533, 0.1932, 0.2272, 0.2568), all old 32³ radii, and the new 32³
radii up to t = 0.125, which agree with the old ones within 0.0001. The results of the old setting stay on record.
