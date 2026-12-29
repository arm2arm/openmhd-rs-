# Cells of similar mass in the cosmological box

Written on 29 December 2026, before the first run. Limits are not changed after a result is known, and failures stay in the record.

In the [boxes so far](../README.md) cells neither split nor merge, and at z = 0 their masses range from 0.03 to 69 times the mean. The heaviest cells sit in the
halos, where galaxies should form. The [roadmap](../../../../docs/ROADMAP.md) asks for a comparison that shows conservation before refinement is used there.

`cosmic-box gas-refined` joins cells below 0.5 of the mean mass to their neighbours after a step of gravity and splits those above 2 times the mean mass.
The neighbourhoods of all cells changed in one step are disjoint, so some of them have to wait. The code is
[`Gas::adapted`](../../../../crates/galaxy-sim/src/gas/adapt.rs). The number of cells is free. It works in one process and without stars.

## Runs

The boxes of stage 2 in [the older protocol](../PROTOCOL.md), 50 Mpc/h from z = 63 to 0, from the same start file. The motion of the mesh is `Collapsing`.

| Run | Program | Cells at the start, and particles |
|---|---|---|
| `refined-32` | `cosmic-box gas-refined` | 32³ + 32³ |
| `refined-64` | `cosmic-box gas-refined` | 64³ + 64³ |

They are compared with `collapsing-32` and `collapsing-64` of [the comparison of the motions](../motion/README.md), and with the runs with dark matter alone.
`refined-64` starts only if `refined-32` reaches z = 0.

## Limits at both sizes

1. The five limits of stage 2, as [judge.py](../judge.py) checks them. They include the mass of the gas, the momentum and the energy.
2. At most 1% of the steps repeated.
3. At z = 0 at most 5% of the gas mass is in cells below 0.5 or above 2 times the mean mass.
4. At 64³ the mass M200 of the largest halo is within 5% of `collapsing-64`, and the mean temperature by mass differs from it by less than `collapsing-32` does.

## Reported without a limit

The number of cells, joins and splits, the steps and the time. The temperature of the median cell, the gas mass above 100 000 K, the temperature, gas fraction and
profile of the largest halo, and whether they come closer to the published box with 128³ cells, which used `Flow`.

## What follows

If all limits hold, new boxes without stars may use `gas-refined`. It does not become the default. Stars, several processes and the convergence of the
temperatures are separate steps. If one fails, the boxes stay without refinement, and the reason is written down.
