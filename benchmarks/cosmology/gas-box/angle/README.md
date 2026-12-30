# Steering only cells with a wide face: results

The rules are in [PROTOCOL.md](PROTOCOL.md) and were written before the first run. Both boxes reached z = 0 on 30 December 2026.

**All three rules hold at 32³ and 64³, so `cosmic-box gas` now moves its mesh with `Angled`.** Runs that began with another motion keep it.

**Against AREPO five of seven limits hold at 64³, so the two codes are still not in agreement by the registered rule.** The [cause](heat/README.md) is an energy that AREPO gains from nowhere. The mean temperature is much closer: 2.3% apart instead of 7.4%.
The mass of the largest halo and its temperature still miss their limits, by less than before.

## Rules at z = 0

<!-- replay: python3 tables.py rules -->

| Required | `angled-32` | `angled-64` | Limit |
|---|---|---|---|
| Energy equation, open part over kinetic energy | 0.34% | 0.09% | 2.00% |
| Total momentum over the sum of its sizes | 4.9e-14 | 4.6e-14 | 1.0e-06 |
| Change of the gas mass | 0.0e+00 | 1.8e-12 | 1.0e-10 |
| Power of all matter against the run with dark matter alone | 1.25% | 1.35% | 2.00% |
| Power of gas against dark matter, k < 0.4 h/Mpc | 4.45% | 1.74% | 5.00% |
| Repeated steps | 0% | 0% | 1% |
| Mean mass of a cell over that of all, by density | 0.66 to 1.19 | 0.76 to 1.19 | 0.5 to 2 |

The last row covers every half decade of density with at least 1% of the gas. The next table shows these steps, with the mean mass of a cell over that of all cells. With `Collapsing` the cells of dense gas are up to
eight times too heavy, so the grid is coarsest where it should be finest. With `Angled` that is gone.

<!-- replay: python3 tables.py masses -->

| Density over the mean | `collapsing-32` | `angled-32` | `collapsing-64` | `angled-64` |
|---|---:|---:|---:|---:|
| 0.032 to 0.1 |  |  | 0.56 | 0.76 |
| 0.1 to 0.32 | 0.63 | 0.81 | 0.60 | 0.81 |
| 0.32 to 1 | 0.70 | 0.88 | 0.68 | 0.90 |
| 1 to 3.2 | 0.84 | 1.00 | 0.80 | 1.02 |
| 3.2 to 10 | 0.99 | 1.09 | 0.88 | 1.10 |
| 10 to 32 | 1.11 | 1.19 | 0.95 | 1.09 |
| 32 to 1e+02 | 1.31 | 1.17 | 1.09 | 1.02 |
| 1e+02 to 3.2e+02 | 1.94 | 1.13 | 1.38 | 0.98 |
| 3.2e+02 to 1e+03 | 3.16 | 1.09 | 2.03 | 1.00 |
| 1e+03 to 3.2e+03 | 5.37 | 0.93 | 3.52 | 1.10 |
| 3.2e+03 to 1e+04 | 8.05 | 0.66 | 5.75 | 1.19 |
| 1e+04 to 3.2e+04 |  |  | 8.03 | 1.01 |

## Against AREPO

<!-- replay: python3 tables.py limits -->

| Difference at z = 0 | `Angled`, 64³ | Limit | `Collapsing`, 64³ | `Angled`, 32³ | `Collapsing`, 32³ |
|---|---:|---:|---:|---:|---:|
| Power of all matter, k below a quarter of the Nyquist wavenumber | 1.4% | 2% | 1.8% | 2.0% | 2.2% |
| Power of the gas, k < 0.4 h/Mpc | 1.9% | 5% | 2.3% | 9.0% | 10.6% |
| M200 of the largest halo | **7.0%** | 5% | 7.7% | 10.6% | 2.0% |
| Its gas over the cosmic share | 3.4% | 5% | 3.3% | 40.9% | 43.4% |
| Its temperature | **10.9%** | 10% | 12.9% | 49.1% | 81.5% |
| Mean temperature by mass | 2.3% | 10% | 7.4% | 21.2% | 26.3% |
| Number of halos with at least 100 particles | 4.0% | 10% | 5.6% | 0.0% | 0.0% |

Only the first column decides. The verdict on `Collapsing` is in [its own record](../arepo/README.md) and does not change.

<!-- replay: python3 tables.py numbers -->

| At z = 0, 64³ | `Collapsing` | `Angled` | AREPO |
|---|---:|---:|---:|
| Mean temperature by mass, million K | 2.43 | 2.55 | 2.61 |
| Temperature of the median cell, million K | 0.25 | 0.35 | 0.52 |
| Gas mass above 100 000 K | 61% | 62% | 71% |
| Largest halo, M200 in 1e14 Msun/h | 1.37 | 1.36 | 1.26 |
| Its temperature, million K | 16.0 | 16.3 | 18.0 |
| Its gas over the cosmic share | 91% | 91% | 88% |
| Halos with at least 100 particles | 178 | 175 | 168 |
| Cell masses over the mean | 0.03 to 69.1 | 0.05 to 11.2 | 0.13 to 3.3 |

## What is left

The heavy cells were not the main reason for the colder and denser gas in the halos. The table gives the share of the gas mass and its mean temperature in million K at 64³.
Above 1 000 times the mean density this program still has 11.4% of its gas and AREPO 3.8%, and the gas of AREPO there is about 1.7 times as hot.

<!-- replay: python3 tables.py density -->

| Density over the mean | `Collapsing` | `Angled` | AREPO |
|---|---:|---:|---:|
| 0.1 to 1 | 19.8% at 0.092 | 20.6% at 0.083 | 22.4% at 0.11 |
| 1 to 10 | 25.7% at 0.56 | 28.5% at 0.54 | 33.2% at 0.72 |
| 10 to 100 | 22.7% at 2.2 | 21.8% at 2.3 | 25.7% at 2.7 |
| 100 to 1000 | 16.6% at 5.2 | 16.3% at 5.4 | 13.4% at 8.1 |
| 1000 to 10000 | 11.3% at 7.7 | 10.0% at 10 | 3.8% at 18 |
| 10000 to 100000 | 2.3% at 9.6 | 1.4% at 14 |  |

The largest halo has 1.33e14 Msun/h in this program's run with dark matter alone, 1.36e14 with gas and 1.26e14 in AREPO. With dark matter alone AREPO has 1.28e14, so gravity itself already makes 3.7% of the difference.

**The rest has a cause.** This program takes the work that gravity does on gas moving between the cells from the heat. AREPO gains that energy from nowhere. Without this work all seven limits hold at 32³ and 64³. See [where AREPO's extra heat comes from](heat/README.md).

## Reported without a limit

`angled-64` took 1 877 steps of 3.06 s on one node with 48 cores, `collapsing-64` 1 906 steps of 2.66 s on another one. Neither repeated a step.
At 32³ it was 1 013 steps of 0.53 s against 1 029 of 0.44 s.

The rows come from commit 0bf09f201. Its command `cosmic-box gas-angled` is now `cosmic-box gas`, and `cosmic-box gas` of that commit is now `cosmic-box gas-collapsing`.

Final states, 48 MB at 64³ and not in the repository, SHA-256: `angled-32` `4ff38cedc6bb8929230e0e4140b146b6aac8200c4629ed58a637d618f164a8b7`, `angled-64` `ff77cf4cd963f3a0aaba0ff2e79d5421bc0af231743097ee7e31ab9e0361f103`.

## What this does not show

- Only gas without cooling, stars or black holes was compared. Boxes with stars keep `Flow`.
- The grid stops at 64³. Between 32³ and 64³ the mean temperature still rises by 0.72 million K here and by 0.39 in AREPO, much more than the 0.06 between the codes at 64³.
- Cells are not joined or split here. That was [withdrawn](../refinement/README.md) with the older motion and needs a new registration.
