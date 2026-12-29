# Two mesh motions in the same cosmological box

Written on 29 December 2026, before the first run. Limits are not changed after a result is known, and failures stay in the record.

The [collapse of cold gas to a plane](../collapse/README.md) needs the mesh motion `Collapsing`. The boxes in
[the results](../README.md) used `Flow`. This comparison asks whether the new motion can replace it there.

## Runs

The boxes of stage 2 in [the older protocol](../PROTOCOL.md): 50 Mpc/h, z = 63 to 0, from the same start file.

| Run | Program | Cells and particles |
|---|---|---|
| `flow-32` | `cosmic-box gas` | 32³ + 32³ |
| `collapsing-32` | `cosmic-box gas-collapsing` | 32³ + 32³ |
| `flow-64` | `cosmic-box gas` | 64³ + 64³ |
| `collapsing-64` | `cosmic-box gas-collapsing` | 64³ + 64³ |

All four use one program from one commit, and both runs of a size the same number of threads on the same kind of node.
The 64³ runs start only if both 32³ runs reach z = 0. The runs with dark matter alone are those of the older results.

## Required of `Collapsing` at both sizes

1. The five limits of stage 2, as [judge.py](../judge.py) checks them.
2. At most 1% of the steps repeated.
3. For each number in the list below, the difference between the motions at 64³ is smaller than the difference between
   32³ and 64³ with `Flow`: mean temperature by mass, temperature of the median cell, gas mass above 100 000 K,
   mass, temperature and gas fraction of the largest halo.

`Collapsing` becomes the motion of new boxes only if all three hold. Otherwise `Flow` stays, and the reason is written down.
Old runs keep the motion they had.

## Reported without a limit

Steps and time per run, the range of the cell masses, the power of the gas, and whether `flow-32` and `flow-64` still give the numbers
in the older record. The program has changed since then, but its `Flow` steps should not have.
