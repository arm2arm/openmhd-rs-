# The shock of a collapsing plane, against an independent solution

Registered on 29 December 2026, before any run with more than 8³ cells.
It belongs to the open item "Resolve the gas shock and quantify heating before the fold" of the [roadmap](../../../../docs/ROADMAP.md).

## Question

Does the moving mesh with `Motion::Collapsing` find the shock of cold gas that collapses with dark matter to a plane?
How much heat does it make before the first shells meet, where nothing but compression should warm the gas?
The older studies of the item used another program with at most 128 layers and could not support a jump at the shock.

## Case

The case of the test `zeldovich_wave_collapses`: x = q - a sin(2πq) / 2π, 16% gas, 84% dark matter, mean density 1, H = 1 / a^1.5.
The speed of sound is 1e-3 at mean density. The run goes from a = 0.1 to 1.5. The first shells meet at a = 1.

| Run | Cells and particles | Time step | Ranks |
|---|---|---|---:|
| 32 | 32³ each | as in the test | 1 |
| 32-ranks | 32³ | as in the test | 3, in one process |
| 64 | 64³ | as in the test | 1 |
| 64-finer | 64³ | all limits halved | 1 |
| 128 | 128³ | as in the test | 1 |

The program is `crates/galaxy-sim/examples/plane-collapse.rs`. The run with 128³ starts only if the one with 64³ reaches a = 1.5.
It may take 12 hours on one node. If it stops at that limit, the epochs that it reached count and the others fail.

## Reference

[reference.py](../collapse/reference.py) solves the same equations in one dimension with 4096 layers of constant mass. It shares no code with the mesh.
Its results with 32, 64, 128 and 2048 layers are kept for comparison. They are not limits.
Before a = 1 the heat of gas that is only compressed is known exactly. That value replaces the reference there, because the reference itself makes too much heat.

## Measures

[profile.py](profile.py) computes all of them from the tables of the program. Both sides of the plane are averaged.

- The gas on each side is cut into 16 parts of equal mass. For each part: density, speed towards the plane, heat per mass, and the mean of log10 of the
  entropy over its first value. The error is the mean difference from the reference, relative for density, over the largest speed for the speed,
  over the summed heat for the heat, and in dex for the entropy.
- The front is the place where the speed has fallen to half its largest value. It is given as gas mass inside, over the mass of one side, and as distance.
- The jump is the most heat per mass behind the front over ½ Δv². It is 1 for a strong shock in cold gas. The reference gives 0.98 at a = 1.5.
- The fold is the greatest distance that dark matter has reached beyond the plane. It shows the collisionless matter apart from the gas.

## Limits

They were chosen from the errors that the one-dimensional solution makes with as many layers, before any profile of the mesh was seen.
Known before was only the total heat at a = 1.5 with 32³ cells, 6.9% too high.

Before the fold, for 64³ and 128³:

| Measure | Limit |
|---|---:|
| Total heat against pure compression, a = 0.5, 0.8 and 0.9 | 10% |
| Excess heat at a = 0.95, over the heat of the reference at a = 1.1 | 1% |
| Gas with less than 90% of its first entropy, a = 0.5 to 0.95 | 1% of the mass |

After it, at a = 1.2, 1.35 and 1.5:

| Measure | 64³ | 128³ |
|---|---:|---:|
| Total heat | 10% | 5% |
| Mass inside the front | 0.031 (one layer) | 0.016 (one layer) |
| Distance of the front | 30% | 15% |
| Density | 15% | 10% |
| Speed | 2% | 1% |
| Heat | 20% | 10% |
| Entropy | 0.40 dex | 0.25 dex |
| Distance of the fold | 10% | 5% |
| Jump, at a = 1.5 only | 0.85 to 1.10 | 0.85 to 1.10 |

For every run: energy open at most 2% of the kinetic energy at a = 1.5, momentum at most 1e-6 of the sum of its sizes, and at most 5% of the steps repeated.

Between runs:

1. The errors of density, speed, heat and entropy fall from 32³ to 64³ and from 64³ to 128³ at each of the three epochs.
2. The finer time step at 64³ moves the front by at most 0.016 in mass and the total heat by at most 3% at the three epochs, and `64-finer` keeps all limits of 64³.
3. All tables of `32-ranks` are the same as those of `32`, except the seconds.

## What follows

If every limit holds, the item can be closed for this program with this record.
If one fails, it stays open, the failure is recorded, and no limit changes afterwards.
Either way the result holds for a plane wave on a lattice with gravity softened at 4% of the spacing. It does not repair the older program
in `benchmarks/cosmology/coupled-box`, and gas with its own time step in each cell is not part of this program.
