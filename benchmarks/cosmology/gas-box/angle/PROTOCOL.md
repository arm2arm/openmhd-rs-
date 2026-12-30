# Steering only cells with a wide face

Written on 29 December 2026, before the first run of the program that is judged here. Limits are not changed after a result is known, and failures stay in the record.

## Why

The gas box is [not in agreement with AREPO](../arepo/README.md) at 64³. One difference is the masses of the cells. In this program they drift to between
0.03 and 69 times the mean, and the heavy ones sit in the dense gas, where the grid should be finest. The motion `Collapsing` steers a site as soon as it is far from the
centre of its cell. Vogelsberger et al. (2012, MNRAS 425, 3024, section 2.2.2) found that this moves the mesh out of dense gas. They steer a cell only if one of its faces is seen
from the site under a large angle.

The motion `Angled` follows them. For each cell α is the largest √(A/π)/h over its faces, with the area A and the distance h from the site to the face. Below α = 0.75 · 2.25 the site moves with
the gas. From there to 2.25 the steering grows to half the speed of sound, towards the centre. Flat cells of a collapsing layer keep the steering of `Collapsing` along and across the layer, in the same part.
The time step is limited as with `Collapsing`.

## Runs

The boxes of the [comparison of motions](../motion/PROTOCOL.md): 50 Mpc/h, z = 63 to 0, from the same start file, without joining or splitting of cells.

| Run | Program | Cells and particles |
|---|---|---|
| `angled-32` | `cosmic-box gas-angled` | 32³ + 32³ |
| `angled-64` | `cosmic-box gas-angled` | 64³ + 64³ |

They are compared with `collapsing-32` and `collapsing-64` of that record, with the runs of dark matter alone, and with `arepo-64`.

## Required of `Angled` at both sizes

1. The five limits of stage 2, as [judge.py](../judge.py) checks them.
2. At most 1% of the steps repeated.
3. Even masses. The gas is sorted by its density over the mean, in steps of half a decade. In every step that holds at least 1% of the gas, the mean mass of a cell is between 0.5 and 2 times
   that of all cells. (`Collapsing` has 5.4 and 8.1 in the two densest such steps at 32³.)

`cosmic-box gas` changes to `Angled` only if all three hold. Old runs keep the motion they had.

## Against AREPO

The seven limits of [the comparison with AREPO](../arepo/PROTOCOL.md#limits), between `angled-64` and `arepo-64`. The pair counts as in agreement only if all seven hold.
The verdict on `Collapsing` stays as it is.

## Known before

Trials at 32³ with an earlier form of the rule, in a program that is not in the repository. The variant that became `Angled` repeated no step, had a mean temperature of 1.83 million K
(`Collapsing` 1.76, AREPO 2.22) and mean masses between 0.66 and 1.19 in the steps of rule 3. The first form without the steering of flat cells
repeated 227 steps, and a form that adds the shear to the speed of sound repeated 57. A fourth trial let the sites move with the velocity of the gas after half of the step. It changed the mean temperature to 1.87
million K and nothing else, so it was dropped. No box with this rule was seen at 64³.

## Reported without a limit

Steps and time, the range of the cell masses, and the table of densities and temperatures.
