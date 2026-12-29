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
