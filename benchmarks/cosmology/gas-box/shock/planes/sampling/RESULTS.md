# Can a 64-layer observation locate the gas front?

**Yes, narrowly.** At a = 1.20 the 4096-layer reference projected
onto the 64-layer staggered mesh places the front **26.716%** too far
out. The limit is 30%. The archived curvature evolution gives
**47.819%** on that mesh and **47.817%** on its finer clock.
The excess beyond coarse sampling is 21.103 and 21.102 percentage
points respectively. These are differences between measurements.
The original [failed verdict](../RESULTS.md) is unchanged.

## Recovering the state

The archive stores only 16 rounded mass bins per side. These cannot
supply even the 32 individual cell widths needed for N = 64.
I replayed the unchanged 2df090b16 reference generator on REANA and
saved both sides before reduction. All ten rows, every field and bin,
matched the archived values at their printed precision at 32, 2048
and 4096 layers. The original unrounded bytes were unavailable.
The 4096 replay's native two-sided position at 1.20 was 0.0068282230.
The denominator throughout remains **0.00682822**, including when
scoring 2048. See the [registration](PROTOCOL.md), [workflow records](provenance.json),
[raw replay states](states), [measurements](scores.json) and [instructions](REPLAY.md).

For each primal mass interval I summed momentum, thermal energy,
width and mass-weighted log entropy. For the staggered projection
I integrated momentum over a full mass interval centred on each
boundary, then averaged the two boundary velocities, as in plane-work.
This is a choice of projection because the reference stores cell
velocities. Both tilings align exactly with fine mass boundaries.
I retained the kinetic variance separately. At 64 and 1.20 the dual
variance energy was 5.3322 × 10⁻⁶. Counting it as heat would change the
comparison. All integral closure errors were ≤4.45 × 10⁻¹⁶.
Periodic pulse, uniform flow and known-front tests passed separately.

## Resolution and staggering

Each entry is signed gas front radius error in percent after the
original half-speed diagnostic on each side. The two sides agree to
1.23 × 10⁻¹² of the reference radius across the replay projections.
The cell column uses direct primal momentum. Only the dual column
includes the plane-work velocity staggering.

| Layers | 1.20 cell | 1.20 dual | 1.35 dual | 1.50 dual | 1.20 dual from 2048 | Radius limit |
|---|---:|---:|---:|---:|---:|---:|
| 32 | 81.61 | 65.87 | 43.05 | 34.58 | 65.44 | — |
| 64 | 24.27 | 26.72 | 17.92 | 13.30 | 26.50 | 30% |
| 128 | 15.21 | 14.31 | 8.63 | 7.10 | 14.01 | 15% |

The native 2048 front is 0.594% farther out at 1.20. The projected
64-layer error changes by only 0.212 percentage points between
references. This check estimates resolution sensitivity, without
bounding the continuum error. The 128 row samples a reference,
with no additional evolution at that size.

At 64 the projected 4096 gas would also meet the three post-fold
profile, front mass and total heat limits. The largest speed error is
0.235% or less. Density, heat and entropy bins change from their
unrounded native values by at most 2.05 × 10⁻¹², 5.09 × 10⁻¹⁵ and
5.83 × 10⁻¹³ dex respectively. At 1.50 the projected 64-layer jump
proxy is 0.895 inside 0.85–1.10. At 128 it is **1.579**, outside
that interval despite the smaller radius error. Neither projection
constitutes a passing physical run. There is no projected dark fold
or new shock acceptance.

## What changes during evolution?

At the original reference mass 0.357403 the 64-layer boundary
interpolation already puts the restricted radius 21.691% too far out.
This is 21.691 of the 26.391 percentage points in the [earlier
fixed-mass discrepancy](../distance.json). The evolved excess at fixed
mass is only 4.701 points. The rest of the 21.103-point difference
between measured front positions, 16.403 points, involves velocity
selection and interpolation. The measured mass moves from 0.359427
to 0.364731, a shift of 0.170 of a cell. On the finer clock it is
0.364729. The peak inward speed barely changes, 0.20856 to 0.20868.

The table covers the positive side at 1.20. Numbering starts at zero
at the plane. Each pair is the dual projection followed by the
curvature run. Width is in box lengths, velocity is inward and
canonical, heat is internal energy per gas mass.

| Layer | Width | Velocity | Heat |
|---|---:|---:|---:|
| 9 | 0.001241 / 0.001415 | 0.00185 / −0.00012 | 0.01174 / 0.01236 |
| 10 | 0.001547 / 0.001536 | 0.00867 / 0.00670 | 0.01433 / 0.01634 |
| 11 | 0.005247 / 0.004528 | 0.10413 / 0.08799 | 0.00708 / 0.00423 |
| 12 | 0.009325 / 0.009214 | 0.19659 / 0.18338 | 0.0000013 / 0.0000013 |
| 13 | 0.011083 / 0.011069 | 0.20259 / 0.20266 | 0.0000011 / 0.0000011 |

Both half-speed crossings lie between centres 11 and 12. The
projected front is at 0.00865243, the evolved one at 0.01009342.
The native velocity rise from 10% to 90% of peak spans 0.00248
of one side's mass versus one coarse interval of 0.03125.
Projection widens it to 0.05551 and evolution gives 0.06424.
Corresponding radial widths are 0.000442, 0.009549 and 0.011705.
Thus the coarse grid cannot resolve the native transition and the
evolved profile broadens it further. The 2048 native mass width is
0.00377. Neither native width is a measured physical shock thickness.

The evolution contribution depends on the state and resolution.
At 1.20 for local stress it is −14.56, +23.95 and +13.53 points on
32, 64 and 128 layers. With common strain it is +57.84, +29.81 and
+12.99. It cannot be removed as a constant offset. The reference
and plane-work also differ in force representation, dark sampling
and gas evolution. The residual alone cannot isolate viscosity.

## Independent conservative stress control failed

The [one additional experiment](COMPACT.md) set the quadratic pressure
scale from a steady two-interval shock model. The same positive pressure
is used for opposing impulses and for thermal work. Five Rust methods
passed and the previous local, strain and curvature 64/1 outputs
reproduced byte for byte before the three runs. All 17 REANA workflows
for this study completed with verified receipts and outputs. The
[compact runs](compact-provenance.json) used 842e03ced and the original
two clocks. [Full measurements](compact.json) include both old and new
velocity variation and the unchanged [cold screens](../COLD.md).

| 64 layers | 1.20 | 1.35 | 1.50 | Limit |
|---|---:|---:|---:|---:|
| Front distance, standard (%) | **51.273** | **33.593** | 28.027 | 30 |
| Front distance, finer (%) | **51.271** | **33.591** | 28.026 | 30 |
| Speed, standard (%) | 0.973 | 1.277 | **2.137** | 2 |
| Speed, finer (%) | 0.974 | 1.276 | **2.137** | 2 |
| Density, standard (%) | 7.82 | 5.57 | 8.11 | 15 |
| Heat profile, standard (%) | 8.93 | 12.95 | 11.09 | 20 |
| Total heat, standard (%) | +5.57 | +3.86 | +2.71 | ±10 |
| Dark fold distance, standard (%) | 0.271 | 0.150 | 0.206 | 10 |

Both clocks fail the same three checks. Every other applicable screen
held. At 1.20 the standard rise narrowed from 0.06424 to 0.06112 in
mass and 0.011705 to 0.010764 in radius. The fixed-mass error fell
from 26.39% to 25.39%, yet the front mass offset grew from 0.00733 to
0.00864. Layer 11 slowed further to 0.08233, while layer 12 increased
to 0.18555. The half-speed crossing moved outward. The normalized
velocity variation inside the reference mass grew from 0.180 to 0.300
at 1.20 and from 0.601 to 0.829 at 1.50. It includes genuine gradients
as well as oscillations. The final jump proxy was 1.00365, and the
pre-fold heat excess at 0.90 fell from 0.534% to 0.223% at 64.
Neither makes up for worse position and speed.

All four profile errors decreased from 32 to 64 at each scored epoch.
Clock differences were at most 4.14 × 10⁻⁶ in relative heat and
1.10 × 10⁻⁶ in front mass. The three histories took 15,167 steps
in total with no retries, at most ten trials, minimum pressure
2.088 × 10⁻⁸ and maximum fractional entropy loss 6.44 × 10⁻¹⁵.
Momentum change was below 1.41 × 10⁻¹⁶, impulse, work-chain and
mechanical errors below 1.16 × 10⁻¹⁶ and the largest final open
energy magnitude was 2.45 × 10⁻⁷ of kinetic or less.

**Reject the reduced stress.** The 64-layer sampling leaves about
3.28 percentage points below the radius limit. Reducing the width
alone did not put the correct velocity and heat in the crossing cell.
The mass and velocity structure of that cell remains unresolved.
No estimator change, larger evolution, tuning series or 3D escalation
followed. The previous 3D density, heat and fold failures stand.
