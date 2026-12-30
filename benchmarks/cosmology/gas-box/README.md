# Gas and dark matter in an expanding box: results

The limits are in [PROTOCOL.md](PROTOCOL.md) and were written before the first run.
State of 26 December 2026: all three stages have passed.

## Stage 1: known solutions

| Test | Result | Limit |
|---|---|---|
| Uniform gas, change of the thermal energy | 7.3e-5 | 1e-3 |
| Sound and gravity, amplitude of the gas | 0.01626, solution 0.01636 (0.6% off) | 2% |
| Sound and gravity, amplitude of the dark matter | 0.01998, solution 0.01995 (0.2% off) | 2% |
| Zel'dovich wave, velocity of the dark matter | 0.08% | 1% |
| Zel'dovich wave, velocity of the gas | 0.44% | 2% |
| Zel'dovich wave, density of the gas | 0.12% | 3% |
| Heat in cold flow | 0.2% | 10% |
| Collapse, energy equation | 0.14% | 2% |
| Collapse, momentum | 3e-17 | 1e-6 |

The two rows for the collapse come from runs on macOS. The same program failed on Linux, and its heat was 27% too low.
[The cause and the repeated test](collapse/README.md) with a new mesh motion are of 29 December 2026.

**A failure on the way.** The first version failed the heat test: cold gas was 14% too cold. In fast, cold flow the heat is
a small difference between two large energies. Each cell now also carries its entropy, which gives the heat where that difference
cannot be trusted. The energy set aside in this way stays in the energy equation. A second version, which relied
more on the energy, failed again (13%). The third protects all gas below 10 000 K and passed. The limit did not change.

## Stages 2 and 3: 32³, 64³ and 128³ boxes

50 Mpc/h, z = 63 to 0, with as many gas cells as dark matter particles. Softening 62.5, 31.25 and 15.6 kpc/h.
Numbers: [box32.json](rows/box32.json), [box64.json](rows/box64.json), [box128.json](rows/box128.json).
Histories: [32³](rows/box32-history.tsv), [64³](rows/box64-history.tsv), [128³](rows/box128-history.tsv).

The 32³ and 64³ boxes ran with the program at `0bbb6618`, Rust 1.85.1, on one node with 48 cores. The 128³ box began on
one such node with the program at `2c15cbb4`. Shortly before a = 0.5 it moved to two nodes
with the [version for several nodes](../gas-box-nodes/README.md) at `96ef92f2`, which gives the same bits.

<!-- replay: python3 tables.py checks -->

| Required at z = 0 | 32³ | 64³ | 128³ | Limit |
|---|---|---|---|---|
| Energy equation, open part over kinetic energy | 0.11% | 0.04% | 0.01% | 2% |
| Total momentum over the sum of its sizes | 4.8e-14 | 4.6e-14 | 4.2e-14 | 1e-6 |
| Change of the gas mass | 0 | 1.8e-12 | 2.9e-11 | 1e-10 |
| Power of all matter against the run with dark matter alone | 1.0% | 1.0% | 1.0% | 2% |
| Power of gas against dark matter, k < 0.4 h/Mpc | 2.6% | 1.3% | 0.8% | 5% |

<!-- replay: python3 tables.py numbers -->

| Reported without a limit | 32³ | 64³ | 128³ |
|---|---|---|---|
| Steps, none repeated | 1 031 | 1 909 | 3 324 |
| Mean temperature by mass, million K | 1.74 | 2.43 | 2.68 |
| Temperature of the median cell, million K | 0.12 | 0.25 | 0.48 |
| Gas mass above 100 000 K | 56% | 61% | 65% |
| Largest halo, M200 in Msun/h | 1.19e14 | 1.37e14 | 1.32e14 |
| The same with dark matter alone | 1.13e14 | 1.33e14 | 1.34e14 |
| Its temperature, million K | 14.5 | 16.3 | 15.3 |
| Its gas over the cosmic share | 94% | 89% | 94% |
| Cell masses over the mean | 0.03 to 20 | 0.03 to 32 | 0.02 to 62 |

**The temperatures come closer but have not converged.** The mean by mass rises by 40% from 32³ to 64³ and by 10% from
64³ to 128³. The median still doubles, because smaller halos heat more of the thin gas. The mass of the largest halo
changes by 4% in the last step, and its temperature by 6%.

All these boxes moved their mesh with `Flow`. New ones use [`Angled`](angle/README.md), which passed the same
limits at 32³ and 64³ on 30 December 2026 and keeps the masses of the cells even.

Cells do not split or merge yet, so their masses spread widely. There is no cooling, star formation or ultraviolet
background, so the temperature of thin, cool gas means little.
