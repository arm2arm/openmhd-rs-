# Gas and dark matter in an expanding box: results

The limits are in [PROTOCOL.md](PROTOCOL.md) and were written before the first run.
State of 24 December 2026: stage 1 and the 32³ box of stage 2 have passed. The 64³ box is running.
Stage 2 is not complete, so the 128³ box has not started.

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

**A failure on the way.** The first version failed the heat test: cold gas was 14% too cold. In fast, cold flow the heat is
a small difference between two large energies. Each cell now also carries its entropy, which gives the heat where that difference
cannot be trusted. The energy set aside in this way stays in the energy equation. A second version, which relied
more on the energy, failed again (13%). The third protects all gas below 10 000 K and passed. The limit did not change.

## Stage 2: 32³ box

50 Mpc/h, 32³ gas cells and 32³ dark matter particles, z = 63 to 0 in 1 031 steps, none repeated. Softening 62.5 kpc/h.
Program at `0bbb6618`, Rust 1.85.1. Numbers: [box32.json](results/box32.json), [history](results/box32-history.tsv).

| Required at z = 0 | Result | Limit |
|---|---|---|
| Energy equation, open part over kinetic energy | 0.11% | 2% |
| Total momentum over the sum of its sizes | 4.8e-14 | 1e-6 |
| Change of the gas mass | 0 | 1e-10 |
| Power of all matter against the run with dark matter alone | 1.0% | 2% |
| Power of gas against dark matter, k < 0.4 h/Mpc | 2.6% | 5% |

Reported without a limit:

- Mean temperature by mass 1.7 million K, median cell 0.12 million K. 56% of the gas mass is above 100 000 K.
- Largest halo: M200 = 1.19e14 Msun/h (1.13e14 with dark matter alone), r200 = 0.80 Mpc/h, 14.5 million K, 94% of the cosmic share of gas.
- Cell masses reach from 0.03 to 20 times the mean, because cells do not split or merge yet.

There is no cooling, star formation or ultraviolet background, so the temperature of thin, cool gas means little. One resolution
says nothing about convergence.
