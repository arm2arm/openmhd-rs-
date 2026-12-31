# Third registration: cells below half the mean mass joined

Registered on 29 December 2026, after the failures of the [first](PROTOCOL.md) and the [second](MERGING.md) registration.

## What was known

Two remedies were tried with 64³ cells after the second failure. Both runs were trials and count for nothing.

- A changed rule for sites that come close to each other, with the threshold of 0.1 as before: 729 repeats in 268 steps by a = 1.026. It was dropped.
- The threshold at **0.5** of the mean mass, and no other change: no step repeated up to a = 1.45, where this was written, and 22% of the cells joined.
  Its total heat at a = 1.2 and 1.35 was seen, 5% and 3% above the reference. Its profiles were not looked at.

The threshold is the usual one: codes with moving cells keep the mass of a cell within a factor of two of its target. The first pilot with 32³ cells had it too
(0 of 255 steps repeated). It was not taken then because 0.1 changed less.

Heavy cells are not split here. With 16³ cells that breaks the symmetry of the plane, the layer clumps, and the heat at a = 1.5 falls 30% below the reference.

## Runs

`plane-collapse SIDE FINER 1 FOLDER 0 0.5`

| Run | Cells and particles | Time step |
|---|---|---|
| 32-half | 32³ each, done before this registration | as in the test |
| 64-half | 64³ | as in the test |
| 64-half-finer | 64³ | all limits halved |
| 128-half | 128³ | as in the test |

`128-half` starts only if `64-half` reaches a = 1.5. It may take 12 hours on one node. If it stops at that limit, the epochs that it reached count and the others fail.
The code that joins the cells was rewritten after the trial. `64-half` must therefore give the heat of the trial at every epoch, to all printed digits.

## Limits

All measures and limits of [the first registration](PROTOCOL.md) hold without change, for the runs with the same number of cells, and so do its rules between the runs.
The comparison between ranks is not repeated, because cells join in an undivided box only.

The second registration also allowed at most 10% of the cells to be joined. That limit was failed by the trial and is not used here. It protected the resolution, and the
limits on the profiles do that directly. The number is reported.

## What follows

If every limit holds, the item can be closed for this program, with all three records. If one fails, the item stays open and no limit changes.

## Result: failed

Added on 29 December 2026, after `64-half`. Numbers: [64-half.json](rows/64-half.json), [history](rows/64-half-history.tsv).

The run reached a = 1.5 in 401 steps, two of them repeated. 58 761 cells were joined, 22% of all. It failed in two ways.

**The trial was not reproduced.** The heat has all printed digits of the trial up to a = 1. The histories part in the tenth digit at a = 1.0017, two steps after the first
joined cells. The rewritten code adds in another order, so rounding differs. The heat differs by 0.7% at a = 1.05, 0.02% at 1.2 and 0.03% at 1.5.
The registration asked for all digits, so this condition failed.

**Three measures after the fold failed.** Before the fold every limit held. After it the total heat, the mass inside the front and its distance, the speed, the entropy and the jump kept theirs.

| Measure | a = 1.2 | a = 1.35 | a = 1.5 | Limit |
|---|---:|---:|---:|---:|
| Total heat | 5.1% | 3.3% | 0.2% | 10% |
| Density | 12.6% | **17.7%** | **17.9%** | 15% |
| Heat | **25.7%** | **29.2%** | **20.03%** | 20% |
| Distance of the fold | **24.7%** | **10.8%** | 6.5% | 10% |

The largest differences are in the plane itself. There the reference is about 900 times as dense as the mean, and the cells reach 40 to 60 times. What is missing in density is too much in heat:
the innermost sixteenth of the gas has 15 to 23 times the heat of the reference, which is still a small part of all heat.

The errors of density, speed, heat and entropy are smaller than with 32³ cells at all three epochs. The heat error falls from 51%, 44% and 47% to the numbers above.

**The finer time step does not help.** `64-half-finer` ended later, on the same day, after 676 steps with four repeated. It misses the same three measures:

| Measure | a = 1.2 | a = 1.35 | a = 1.5 | Limit |
|---|---:|---:|---:|---:|
| Density | 12.4% | **17.4%** | **17.5%** | 15% |
| Heat | **23.4%** | **28.1%** | 18.9% | 20% |
| Distance of the fold | **24.7%** | **10.9%** | 6.6% | 10% |

Against `64-half` the mass inside the front moves by at most 0.0073 and the total heat by at most 1.3% at the three epochs. Both keep the rule between the runs, 0.016 and 3%.
So the missing density is not an error of the time step. Numbers: [64-half-finer.json](rows/64-half-finer.json), [history](rows/64-half-finer-history.tsv).

**`128-half` was not run**, because a registration that has failed cannot be saved by a finer run. Whether the profiles go on converging is therefore not known.
The item stays open and no limit changes.

The [fourth registration](STACKS.md) looks for the cause with 32³ cells and changes the softening and the motion of the mesh. Its runs [keep every limit](STACKS.md#result-every-limit-holds).
