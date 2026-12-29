# Second registration: the same collapse with nearly empty cells joined

Registered on 29 December 2026, after the run `64` of [the first registration](PROTOCOL.md) had failed and before any run with merging and more than 32³ cells.

## Why

The first run with 64³ cells kept its limits up to the fold and then stopped moving.
One cell lost almost all its gas (1e-4 of the mean mass was left at the lowest point) and set the time step of the whole box. At a = 1.0193 it had repeated 116 of 472 steps,
25% against the registered 5%, and steps were 1e-7 long in a. It was stopped there after 35 minutes. By its own rule the run fails, `64-finer` was not run,
and `128` did not start. **The first registration has failed, and that stays so.**

Two remedies were tried with 32³ cells only:

| 32³ run | Steps repeated | Cells joined | Heat at a = 1.5 against the reference |
|---|---:|---:|---:|
| as registered | 1 of 279 | | +4.7% |
| sites up to 0.5%, 1.5%, 5% and 15% of the spacing off the lattice | 0 to 2 | | -20% to -34% |
| cells below 0.1 of the mean mass joined | 0 of 291 | 562 | +2.8% |
| cells below 0.5 of the mean mass joined | 0 of 255 | 6713 | +1.2% |

Sites off the lattice give a different problem. Every unevenness grows sideways under gravity, the layer breaks into clumps, and no solution in one dimension applies.

Merging is common in codes with moving cells. [`Universe::lightest`](../../../../crates/galaxy-sim/src/cosmic/merge.rs) joins a light cell to its neighbours after a step of gravity,
in proportion to the volume that they gain. Mass, momentum and energy stay the same, and the work of gravity on the moved mass is added to the energy that the gas is owed.
The threshold is **0.1** of the mean mass, the smaller change of the two. The profile errors of the three lattice runs at 32³ differ little, so they did not decide.

## Runs

`plane-collapse SIDE FINER 1 FOLDER 0 0.1`

| Run | Cells and particles | Time step |
|---|---|---|
| 32-joined | 32³ each, done before this registration | as in the test |
| 64-joined | 64³ | as in the test |
| 64-joined-finer | 64³ | all limits halved |
| 128-joined | 128³ | as in the test |

`128-joined` starts only if `64-joined` reaches a = 1.5. It may take 12 hours on one node.

## Limits

All measures and limits of [the first registration](PROTOCOL.md) hold without change, for the runs with the same number of cells.
The comparison between ranks is not repeated: merging works in an undivided box only.
In addition at most 10% of the cells may be joined by a = 1.5.

## What follows

If every limit holds, the item can be closed for this program with both records: the plain lattice fails at 64³, and with merging it passes.
If one fails, the item stays open and no limit changes.

## Result: failed

Added on 29 December 2026, after the two runs with 64³ cells.

Before the fold both kept every limit. At a = 0.5, 0.8 and 0.9 the heat is above that of pure compression by 0.16%, 0.23% and 0.19%, with halved steps by
0.13%, 0.13% and 0.11%. No gas has less than 90% of its first entropy.

After the fold neither reached a = 1.2, and both were stopped by hand.

- `64-joined` stood still at a = 1.046827 from step 421 to 443. Each step was about a quarter of the one before. In step 442 the heat
  rose from 5e-5 to 4e-3 without any motion that could have made it, and what the gas is owed fell by as much. The epoch then moved on, but the same happened again. At a = 1.0638
  the heat was 9.9, over a thousand times the kinetic energy of the gas before it began. By then 157 of 545 steps had been repeated.
- `64-joined-finer` stood still in the same way at a = 1.029347 after 630 steps, 34 of them repeated.

At a = 1.05, after the first jump, the open part of the energy was 0.18% of the kinetic energy, as at a = 1. That check does not see this error, because the gas owes what it gained.

Shrinking steps of this kind mean that two sites run into each other. The gas between them is squeezed without end, and its entropy turns that into heat.
A repeat of `64-joined` that wrote down the smallest cell of each step shows them: 0.10 to 0.3 of the mean mass, just too heavy to be joined, about 1/50 of the
volume of the nearest cell, and a site 1e-5 to 7e-5 away from it, where the cells are 1e-3 wide.

**The second registration has failed too, and `128-joined` was not run.** The [third](HALF.md) joins cells below half the mean mass.
