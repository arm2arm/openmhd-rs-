# How thick is the dust layer?

Written on 25 December 2026, before the runs E, F, G and W and before the second half of run D.
None of the runs has a magnetic field.

Grains sink to the middle plane, and the motions of the gas lift them again. [Rendon Restrepo et al.
(2025)](https://arxiv.org/abs/2503.13136) give the thickness of the dust layer in a disc with its own
gravity. This study compares their formulas with our disc of gas and dust, which
[stirs itself](../gravitoturbulence/README.md).

## Formulas

For small grains, whose stopping time grows as the density falls, their Eq. 12 gives the density of the dust
from that of the gas:

    ρ_d(z) = A ρ_g(z) exp(-ξ² ρ_g(0) / ρ_g(z)),    ξ² = St (1 + α_z) / α_z.

St is the stopping time times Ω in the middle plane. α_z is the diffusion of the dust in the direction of z, in units of
c² / Ω. For a constant stopping time their Eq. 35 gives the ratio of the heights, 1 / √(1 + ξ²). The formulas assume
that α_z is the same for all grains and at all heights. That is what the runs test.

## Runs

The program and setup are those of runs A and D: 5 cells per unit length, β = 10, 1% dust, box 6 high. `St` is the
number given to the program.

| Run | St | Width | End, 1 / Ω | Window |
| --- | ---: | ---: | ---: | --- |
| E | 0.01 | 20 | 200 | 100 to 200 |
| F | 0.03 | 20 | 200 | 100 to 200 |
| D, continued | 0.1 | 20 | 200 | 100 to 200 |
| G | 1 | 20 | 200 | 100 to 200 |
| W | 0.1 | 40 | 100 | 50 to 100 |

The window is ten cooling times long, because shorter ones [failed](../gravitoturbulence/PROTOCOL.md) for runs A and C. W is
too expensive for that and is compared with the same window of D.

## Measurement

All pictures of the window are used, one every 2 / Ω. Heights are the mass-weighted rms distance from the middle plane.
The mean density of the gas in layers of 0.1 goes into the formula. The mass of a cell is spread evenly over its size,
the cube root of its volume. For each run, ξ² is the value for which the formula gives the measured ratio of the heights
of dust and gas. The stopping time in the middle plane is that of the program with the mean density there and the mean speed of
sound.

A dust layer counts as **resolved** if its height is at least 1.5 times the mean size of a cell, weighted with the mass of the dust.

## Checks

1. **Energy and mass.** As in the [disc without dust](../gravitoturbulence/PROTOCOL.md): 5% of the heat lost, from t = 20 to the end, and 1e-9 for gas and dust.
2. **Layers.** One value of (1 + α_z) / α_z, the geometric mean over the resolved runs of E, F, D and G, predicts the ratio of the heights in
   each of them to 15%. At least two runs must be resolved. Otherwise there is no result.
3. **Width.** The heights of the gas and of the dust in W and D agree to 15%, and the stress over pressure to 20%.

Reported without a limit: α_z, the stress of each run over its pressure, the mean square of the vertical velocity, Eq. 35, and the largest
ratio of dust to gas.

## Known before

- Run D to t = 100: the dust has a height of 0.25 and the gas of 0.57 between t = 50 and 100. This is about one cell, so D may not
  count as resolved.
- Run A had 0.082 of the pressure as stress in the window where D had 0.093. The limit of 20% in check 3 allows for such swings.
- With Eq. 35 and the heights of D, the layer of G would be about 0.09 thick, less than half a cell. **G is expected not to be resolved** and then gives only an
  upper limit. The fluid is also at the edge of its [range](../dust/README.md#where-the-fluid-fails) there. F was added for this reason.
- A finer run with dust would settle the question for St = 0.1. It takes more than a day and is not part of this study.

## Change of the program during runs W and F, 26 December 2026

Run W would have taken more than a day longer. At t = 27, before its window, it goes on from its restart file with revision 78d5769c, in which the
processes [divide the disc](../node-scaling/README.md). This changes the order of the sums and nothing in the method: at t = 27.1 the two programs
agree in every printed column of `history.tsv`. Run F does the same before its window, because its job would end too early. The other runs and the first parts
of W and F use 91b1f896. No limit changes.
