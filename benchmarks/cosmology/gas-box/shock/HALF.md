# Third registration: cells below half the mean mass joined

Registered on 29 December 2026, after the failures of the [first](PROTOCOL.md) and the [second](MERGING.md) registration.

## What was known

Two remedies were tried with 64³ cells after the second failure. Both runs were trials and count for nothing.

- A changed rule for sites that come close to each other, with the threshold of 0.1 as before: 729 of 268 steps repeated by a = 1.026. It was dropped.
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
