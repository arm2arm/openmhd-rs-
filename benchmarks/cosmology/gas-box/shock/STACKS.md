# Fourth registration: smooth gravity, and stacks of flat cells that move together

Registered on 30 December 2026, after the failures of the [first](PROTOCOL.md), the [second](MERGING.md) and the [third](HALF.md) registration
and before any run with more than 32³ cells and either of the two changes below.

## Why

The third registration failed after the fold: density, heat and the distance of the fold missed their limits, and a finer time step did not help.
Pilots with 32³ cells looked for the cause. They count for nothing. All of them join cells below half the mean mass, unless noted.
Errors are against the reference at a = 1.2, 1.35 and 1.5. "Inner density" is that of the innermost sixteenth of the gas over the mean. The reference has 868, 914 and 962 there.

| 32³ pilot | Density, % | Heat, % | Fold, % | Inner density |
|---|---|---|---|---|
| one-dimensional solution with 32 layers | 15, 17, 19 | 47, 24, 21 | 3, 2, 1 | 62, 59, 61 |
| as in the third registration | 16, 21, 23 | 49, 45, 47 | 54, 24, 14 | 47, 32, 22 |
| softening 0.25 of the spacing | 12, 18, 22 | 42, 46, 49 | 5, 4, 2 | 61, 34, 24 |
| softening 0.5 | 12, 16, 23 | 40, 35, 45 | 24, 13, 8 | 97, 45, 25 |
| softening 1 | 14, 18, 19 | 62, 41, 42 | 61, 36, 25 | 154, 74, 37 |
| softening 0.25, no cells joined | 12, 21, 24 | 39, 47, 47 | 5, 3, 2 | 59, 30, 25 |
| softening 0.25, cells below 0.25 joined | 13, 21, 23 | 43, 45, 47 | 5, 4, 2 | 59, 32, 25 |
| softening 0.25, all time steps halved | 12, 17, 20 | 54, 47, 50 | 5, 4, 2 | 71, 36, 24 |
| softening 0.25, `Motion::Angled` | 30, 19, 22 | 84, 68, 60 | 5, 4, 2 | 38, 40, 35 |
| softening 0.04, stacks | 17, 18, 19 | 49, 24, 18 | 55, 24, 14 | 89, 83, 77 |
| **softening 0.25, stacks** | 14, 14, 14 | 33, 15, 11 | 5, 4, 2 | 114, 102, 104 |
| softening 0.5, stacks | 19, 16, 16 | 49, 17, 15 | 24, 13, 8 | 116, 103, 93 |

Numbers: [pilots-32.json](rows/pilots-32.json).

They show two causes.

**Gravity was too grainy.** The box softened it over 4% of the spacing, as cosmological runs do. The particles fall on the plane in columns, and with so short a softening
each one feels the others in its column and not a smooth sheet. The dark matter then folds at the wrong distance, whatever the gas does. That a plane wave needs a softening not far below
the spacing to stay free of collisions is known: [Melott et al. (1997)](https://arxiv.org/abs/astro-ph/9609152). A softening of half the spacing or more is itself felt by the fold.

**The layers were mixed after the shock.** Cells in the plane are up to a hundred times wider than thick. If one of them slips sideways a little, its faces tilt and gas goes from layer to layer.
In the one-dimensional solution the innermost gas keeps its density after the fold. In the box it lost more than half of it, with and without joined cells and at any time step.

## What is changed

1. Gravity is softened over **0.25** of the spacing, for gas and dark matter.
2. The mesh moves with `Motion::Stacked`. It is `Motion::Collapsing`, but the sites of a stack of flat cells move sideways together, with the mean velocity of their gas.
   The rule for the stacks is that of `Motion::Columns`, which was written for discs. It needs the whole mesh in one process.

Nothing else is changed. Cells below half the mean mass are joined as in the third registration.

## Runs

`plane-collapse stacked SIDE FINER 1 FOLDER 0 0.5 0 0.25`

| Run | Cells and particles | Time step |
|---|---|---|
| 32-stacked | 32³ each, seen as a pilot; repeated with the program of the other runs | as in the test |
| 64-stacked | 64³ | as in the test |
| 64-stacked-finer | 64³ | all limits halved |
| 128-stacked | 128³ | as in the test |

`128-stacked` starts only if `64-stacked` reaches a = 1.5. It may take 12 hours on one node. If it stops at that limit, the epochs that it reached count and the others fail.

## Limits

All measures and limits of [the first registration](PROTOCOL.md) hold without change, for the runs with the same number of cells, and so do its first two rules between the runs.
The comparison between ranks is not repeated, because stacks and joined cells need an undivided box. The number of joined cells is reported.

## What follows

If every limit holds, the item can be closed for this program, with all four records. If one fails, the item stays open and no limit changes.

A result here holds for a plane wave on a lattice, with this softening and this motion of the mesh. The cosmological box keeps `Motion::Angled` and its short softening:
its haloes are round, their cells are not stacked, and [their gas is tested apart](../angle/heat/README.md).

## Result: every limit holds

Added on 31 December 2026, after `128-stacked`. The state of the evening before is kept below.

`128-stacked` reached a = 1.5 in 594 steps, none repeated. At a = 1.5 the energy equation is open by 4.4e-5 of the kinetic energy, against a limit of 2%, and the momentum by 6.5e-17, against 1e-6.
54 742 cells were joined, 2.6% of all.

| Measure | a = 1.2 | a = 1.35 | a = 1.5 | Limit for 128³ |
|---|---:|---:|---:|---:|
| Total heat | 0.2% | 0.3% | 0.2% | 5% |
| Mass inside the front | 0.0026 | 0.0043 | 0.0002 | 0.016 |
| Distance of the front | 9.7% | 6.2% | 6.1% | 15% |
| Density | 4.7% | 4.8% | 4.8% | 10% |
| Speed | 0.18% | 0.22% | 0.22% | 1% |
| Heat | 2.8% | 1.7% | 1.7% | 10% |
| Entropy, dex | 0.088 | 0.099 | 0.105 | 0.25 |
| Distance of the fold | 0.9% | 0.5% | 0.4% | 5% |
| Jump | | | 0.902 | 0.85 to 1.10 |

Before the fold the heat is within 0.7% of pure compression at a = 0.5, 0.8 and 0.9, and no gas is too cold.

**Between the runs.** The four errors of the first rule fall on every refinement at every epoch:

| Error | Cells | a = 1.2 | a = 1.35 | a = 1.5 |
|---|---|---:|---:|---:|
| Density | 32³, 64³, 128³ | 14.2, 7.3, 4.7% | 13.9, 9.0, 4.8% | 13.9, 8.5, 4.8% |
| Speed | 32³, 64³, 128³ | 2.08, 0.49, 0.18% | 1.49, 0.50, 0.22% | 1.43, 0.59, 0.22% |
| Heat | 32³, 64³, 128³ | 32.8, 8.9, 2.8% | 14.5, 5.8, 1.7% | 11.7, 4.7, 1.7% |
| Entropy, dex | 32³, 64³, 128³ | 0.239, 0.155, 0.088 | 0.269, 0.169, 0.099 | 0.282, 0.165, 0.105 |

The finer time step at 64³ moves the front by at most 0.0007 in mass and the total heat by at most 0.15%. The limits are 0.016 and 3%.

**Three starts.** The first `128-stacked` ended at a = 1.27 when its node failed. The second stood still from a = 0.8 because its node could no longer write to a disk server.
The third used the same program and settings on a node with 96 cores instead of 48 and took 3.2 hours. Up to where the others stopped, all three histories are the same digit by digit, apart from the clock time.
No profile of a 128³ run was looked at before the third had ended.

**What this closes.** By the rule above, the gas shock item of the roadmap closes for this program, with all four records. The first three registrations stay failed.
It holds for a plane wave on a lattice, with this softening and this motion of the mesh. It does not repair the one-dimensional solver, whose [pressure](planes/RESULTS.md), [inertia](planes/inertia/RESULTS.md) and
[subcell](planes/subcell/RESULTS.md) tests keep their failures. It says nothing about the shocks around round haloes in the cosmological box.

Numbers: [128-stacked.json](rows/128-stacked.json) with its [history](rows/128-stacked-history.tsv), [32-stacked.json](rows/32-stacked.json).

## State on 30 December 2026: both runs with 64³ cells hold, 128³ is not finished

Written at 18:20 UTC. **This is no verdict.** The registration needs `128-stacked` and the first two rules between the runs, so the item stays open.

`64-stacked` took 221 steps and `64-stacked-finer` 432, none repeated. Both keep every limit for 64³. The largest errors at a = 1.2, 1.35 and 1.5:

| Measure | 64-stacked | 64-stacked-finer | Limit |
|---|---:|---:|---:|
| Total heat | 0.7% | 0.6% | 10% |
| Mass inside the front | 0.0091 | 0.0085 | 0.031 |
| Distance of the front | 18.7% | 19.2% | 30% |
| Density | 9.0% | 9.7% | 15% |
| Speed | 0.59% | 0.60% | 2% |
| Heat | 8.9% | 10.8% | 20% |
| Entropy, dex | 0.170 | 0.177 | 0.40 |
| Distance of the fold | 2.1% | 2.1% | 10% |
| Jump at a = 1.5 | 1.004 | 1.005 | 0.85 to 1.10 |

Before the fold the heat is within 1.2% of pure compression in the first run and 0.3% in the second. No gas is too cold.

Numbers: [64-stacked.json](rows/64-stacked.json) with its [history](rows/64-stacked-history.tsv), [64-stacked-finer.json](rows/64-stacked-finer.json) with its [history](rows/64-stacked-finer-history.tsv).

`128-stacked` had reached a = 1.2 after 347 steps, none repeated. Its profiles have not been looked at. Its limits are tighter: 10% in density and heat, 5% in the distance of the fold.
When it ends, `profile.py judge rows/reference-4096.json OUT.json 64-stacked 64-stacked-finer 128-stacked` gives the verdict.
