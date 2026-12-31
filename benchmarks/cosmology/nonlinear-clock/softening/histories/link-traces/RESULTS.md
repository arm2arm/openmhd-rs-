# The trajectories separate before the two halo pairs join

30 December 2026 UTC · [Issue #66](https://github.com/arm2arm/openmhd-rs-/issues/66)

**The [original halo comparison](../RESULTS.md) still fails.** At
ε = 20 comoving kpc/h the coarse and local runs count 35 and 42 groups
with 256–511 members. The gap of seven exceeds the limit of 6.48074.
[Two of the seven entries](../bridges/RESULTS.md) arise when groups
connect through different particles. We followed the 19 endpoints of
all 11 critical or indispensable links for those two pairs on the four
Rust clocks. This is a retrospective selection from one box.

## When do their paths separate?

At a = 0.354 all 19 particles are within one softening of their
positions on the coarse clock. At a = 0.595 **the same nine IDs** are
farther away on each of the three refined clocks. At a = 1 all 19
are farther away. The table compares the original local and coarse
histories. Distances are periodic and comoving.

| Scale factor | Median distance (kpc/h) | RMS distance (kpc/h) | Median peculiar velocity difference (km/s) |
| ---: | ---: | ---: | ---: |
| 0.354 | 0.00311 | 0.321 | 0.00335 |
| 0.595 | 7.35 | 211.84 | 13.33 |
| 1.000 | 294.91 | 417.68 | 184.90 |

![Particle distances from the coarse run at all three output epochs](distances.svg)

At the middle epoch only **one** of the [11 links](links.tsv) is
inside the 312.5 kpc/h linking length on any clock. IDs 234470–246757
are linked on coarse, local and joint. The edge 234470–247015 that
eventually holds the local 742 group together still spans 948 kpc/h
on local. ID 234470 already differs from its coarse position by
245 kpc/h and from its coarse velocity by 390 km/s.

For the 5580 group, IDs 1868 and 9998 already differ from their coarse
positions by 472 and 362 kpc/h. They are 1,334 kpc/h apart in the local
run. By a = 1 they are 217 kpc/h apart and indispensable to that join.
The saved epochs do not resolve any intervening crossings.

## How much changes in one synchronized interval?

At each earlier epoch we restarted the original four histories for one
PM step. The RMS difference in the starting force between local and
coarse, divided by the RMS coarse force, rises from 1.47% to 80.76%.
For the long-range PM component these fractions are 0.0323% and
50.80%. Those forces already act on different particle configurations.

We then held the entire coarse input fixed and changed only the clock
settings. Every case stops at the same coarse end time, spanning
Δ ln a = 0.0025. The PM and joint refinements take two steps. The
table gives RMS norms of vector differences from coarse across 19 IDs.
Here x is comoving position and q = a v is canonical momentum per unit
mass. The last two columns separate the net short-range and mesh
impulses. Their norms need not add.

| Start | Refinement | Δx (pc/h) | Δq (km/s) | Δ short (km/s) | Δ PM (km/s) |
| ---: | --- | ---: | ---: | ---: | ---: |
| 0.354 | Local | 0.1550 | 0.000571 | 0.000571 | 5.47 × 10⁻⁸ |
| 0.354 | PM | 0.0540 | 0.0000151 | 0.0000236 | 0.0000132 |
| 0.354 | Joint | 0.1531 | 0.000572 | 0.000574 | 0.0000132 |
| 0.595 | Local | 0.5988 | 0.01294 | 0.01295 | 0.00000237 |
| 0.595 | PM | 0.8255 | 0.00787 | 0.00808 | 0.000504 |
| 0.595 | Joint | 0.8813 | 0.01381 | 0.01385 | 0.000504 |

At the end of the second window the original local and coarse restarts
differ by **212.903 kpc/h** RMS. Using the local clock on both original
inputs gives 212.903 kpc/h again to this precision. Changing only the
clock on the coarse input gives **0.599 pc/h**. The different starting
states account for nearly all the separation by then. These restarts
cannot identify the first cause in the unsaved history.

## Which kicks are sensitive to the clock?

* At a = 0.354 the largest response to refining η on coarse input is
  0.002459 km/s in q for ID 13223. Kicks from faster neighbours change
  by 0.002459 km/s and kicks in its own bin by 0.000000993 km/s.
* At a = 0.595 the largest response switches to **234470**. Its bin
  goes from 3 to 4, halving Δ ln a from 0.0003125. The net change in
  q is 0.050018 km/s. Short kicks in its own bin change by 0.050022,
  faster kicks by 0.00000615 and mesh kicks by 0.00000979 km/s.
* Halving only the PM cap at a = 0.595 gives the largest response on
  **246757**. Its assigned width stays at 0.0003125 throughout, bin 3
  on coarse and bin 2 in each half. The net change in q is 0.03426
  km/s. The short kicks differ by 0.03509 km/s and mesh kicks by
  0.00103 km/s. A PM step also refreshes the neighbours' clocks.
  The two short-kick categories can exchange contributions when bins
  change. Their separate differences of 6.68 and 6.71 km/s nearly
  cancel in this case.

The [closing comparison](CLOSING.md) asks whether the opening clock
would still fit the acceleration at the end of a PM interval. All
570 opening choices match the solver rule. Fourteen closing ratios
exceed unity, each by less than a factor of two. On the local history
the largest is 1.5905 for 234470 at a = 0.595. On the common coarse
input its ratio is 0.669 on both local and coarse, despite having the
largest local response. A trigger based only on the closing ratio
would miss that response. Faster neighbours can also enforce smaller
pair steps than the particle's assigned width.

**The next useful isolation is one midpoint clock update.** On the same
coarse material, compare frozen and refreshed short-range pair clocks
with identical PM kick times, retaining reciprocal kicks. Use a further
refinement as a short-interval reference. This would test the effect
of neighbour bin changes separately from the changed PM kicks. The
current evidence establishes sensitivity, with no error reference for
the unsaved part of either trajectory. It justifies no solver correction
or change to a limit.

## Verification

All 29 independent REANA workflows verified. The [11 Rust controls](controls.json)
preceded [four short replays](late.json) on a separate clustered state
from a = 1 to 1.0048. All 20 ordinary files reproduced the archived
bytes, including both 262,144-particle snapshots in each case.
[Eight original intervals and six common-input cases](windows.json)
followed. Every original interval reproduced the archived times, bin
populations, pair kick counts and finest intervals. A cold restart
recomputes the opening PM force. There is no archived particle output
at the next step for these eight intervals.

All 570 selected particle steps reconciled exactly with the stored
kicks. The largest normalized net momentum drift was 1.30 × 10⁻¹⁷.
These are serial 3D block integrator diagnostics with Rayon workers
and collisionless gravity. The [registered scope](PROTOCOL.md),
[step records](steps.tsv), [per-ID responses](response.tsv),
[closing ratios](closing.tsv), [summary](measurements.json.gz) and
[reproduction instructions](REPLAY.md) preserve the distinction
between these replays and the original **23/24 halo counts and
144/144 power comparisons**.

The [fixed-PM midpoint experiment](../midpoint/RESULTS.md) isolates
the clock change of a close neighbour of 246757, with two additional
levels of local refinement and an unchanged production solver.
