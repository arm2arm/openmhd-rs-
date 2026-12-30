# Where AREPO's extra heat comes from

Registered on 30 December 2026, after the runs with 32³ cells and before the run with 64³ cells had started.

At 64³ the [angled motion](../README.md) missed two of the seven limits against AREPO: the largest halo is 7.0% too heavy and 10.9% too cold. AREPO also has more heat in the box.

## What 32³ showed

Mass moves between the cells during a step. Gravity does work on it, and that work has to be taken from the heat or given to it. This program does so and calls the energy "owed" until it is paid.
Without this work, this program and AREPO gain the same energy from nowhere, about half of the heat of the gas at z = 0. Without it this program also meets all seven limits against AREPO at 32³.

## The run

64³ cells, `cosmic-box gas`, the start and settings of `angled-64`, but without the work of gravity on mass that moves between cells. One node with 48 threads. The change is [no-work.patch](no-work.patch).

## The limits

1. The seven limits of the [comparison with AREPO](../../arepo/PROTOCOL.md) at z = 0, unchanged.
2. The energy that this run and AREPO have gained from nowhere at z = 0, both at 64³, differ by at most 20% of the larger one.
3. At most 1% of the steps are repeated.

## What follows

If the first two hold, the missing work explains the difference between the two programs, and the failed limits of `Angled` say nothing against it. They stay recorded as failed. The default keeps the work, because only then the energy equation closes.
If the first fails, something else is different as well, and the search goes on.
