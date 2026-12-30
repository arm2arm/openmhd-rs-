# Where AREPO's extra heat comes from: results

The rules are in [PROTOCOL.md](PROTOCOL.md) and were written before the run with 64³ cells.

State of 30 December 2026. **All three limits hold at 64³.**

| Limit | Result | |
|---|---:|---|
| Without the work on moved mass, the seven limits against AREPO | all seven | holds |
| Energy from nowhere at z = 0 in this run and in AREPO, at most 20% apart | 2.0% | holds |
| Repeated steps, at most 1% | 0 | holds |

So the missing work explains the difference between the two programs. The two limits that the [angled motion](../README.md) failed at 64³ stay recorded as failed. They say nothing against that motion.
The default keeps the work, because only then the energy equation closes.

## Energy from nowhere

In an expanding box the heat, the kinetic energy and the integral of a dW together stay the same, where W is the potential energy for comoving distances. What this sum gains came from nowhere.
[energy.py](energy.py) computes it for this program from its history and for AREPO from 140 snapshots. [pairs](pairs) sums the potential of every snapshot over all pairs of bodies.
With the state of this program it gives the potential of the program itself, up to a constant, to 0.003%.

<!-- replay: python3 energy.py -->

| Run | Heat at z = 0 | Energy from nowhere | Over the heat | Over the kinetic energy, z = 3 | Over the kinetic energy, z = 1 | Over the kinetic energy, z = 0 |
|---|---:|---:|---:|---:|---:|---:|
| This program, 32³ | 6.44e9 | +0.33e9 | +5% | +0.29% | +0.49% | +0.34% |
| Without the work on moved mass, 32³ | 8.17e9 | +3.93e9 | +48% | +1.19% | +3.95% | +4.24% |
| AREPO, 32³ | 7.81e9 | +3.88e9 | +50% | +1.44% | +4.18% | +4.26% |
| AREPO, 32³, dark matter alone |  | -0.21e9 |  | -0.09% | -0.13% | -0.19% |
| This program, 64³ | 8.97e9 | +0.10e9 | +1% | +0.24% | +0.19% | +0.09% |
| Without the work on moved mass, 64³ | 9.38e9 | +1.87e9 | +20% | +1.61% | +2.37% | +1.77% |
| AREPO, 64³ | 9.18e9 | +1.83e9 | +20% | +1.70% | +2.36% | +1.76% |

- **This program keeps its energy.** At z = 0 0.34% of the kinetic energy is open at 32³ and 0.09% at 64³.
- **The same program without one term does not.** Mass that moves from cell to cell during a step moves in the field of gravity. The work done on it is taken from the heat or given to it. Without it the gas gains heat that nobody paid for.
- **AREPO gains the same energy at every epoch.** At 64³ the two gains stay within 9% of each other from z = 5 to 0. With dark matter alone it does not, so the gain comes from the gas. A reading of the public code found no counterpart of this term. This was measured with one setting of the public version. It is no statement about other settings or versions.
- **Finer grids gain less.** From 32³ to 64³ the gain falls from half of AREPO's heat to a fifth.

## Against AREPO without the work

<!-- replay: python3 energy.py limits -->

| Difference from AREPO at z = 0 | Without the work, 64³ | Limit | With it, 64³ | Without, 32³ | With, 32³ |
|---|---:|---:|---:|---:|---:|
| Power of all matter, k below a quarter of the Nyquist wavenumber | 0.8% | 2% | 1.4% | 1.4% | 2.0% |
| Power of the gas, k < 0.4 h/Mpc | 0.9% | 5% | 1.9% | 3.9% | 9.0% |
| M200 of the largest halo | 5.0% | 5% | 7.0% | 2.1% | 10.6% |
| Its gas over the cosmic share | 0.8% | 5% | 3.4% | 3.4% | 40.9% |
| Its temperature | 2.9% | 10% | 10.9% | 0.3% | 49.1% |
| Mean temperature by mass | 2.2% | 10% | 2.3% | 4.5% | 21.2% |
| Number of halos with at least 100 particles | 0.6% | 10% | 4.0% | 3.3% | 0.0% |

Without the work the mass of the largest halo passes by a hair, with 4.98%. Most of that is gravity: with [dark matter alone](rows/dark-64.json) the two programs already differ by 3.7%.

## Before the fold

The box forms shocks everywhere, so it cannot show whether the term itself is right. The [collapse of cold gas to a plane](../../collapse/README.md) can. Until the first sheet folds, its gas is only compressed, and the exact solution is known. The table has 64³ cells and two clocks, the second with steps half as long.

<!-- replay: python3 plane.py -->

| a | Energy from nowhere | Momentum | Heat of all gas | Heat of the innermost 1/16 | Gas below 90% of its entropy | Repeated steps |
|---:|---:|---:|---:|---:|---:|---:|
| 0.5 | 0.029%, 0.024% | 1.8e-17, 1.2e-16 | +0.16%, +0.13% | +0.44%, +0.38% | 0%, 0% | 0, 0 |
| 0.8 | 0.026%, 0.024% | 1.3e-16, 7.8e-17 | +0.23%, +0.13% | +0.38%, +0.32% | 0%, 0% | 0, 0 |
| 0.9 | 0.028%, 0.023% | 7.4e-17, 6.1e-17 | +0.19%, +0.11% | +0.39%, +0.36% | 0%, 0% | 0, 0 |
| 0.95 | 0.034%, 0.028% | 2.4e-16, 6.1e-17 | +0.29%, +0.24% | +1.27%, +1.31% | 0%, 0% | 0, 0 |

Momentum, energy, entropy, heat and pressure agree together: no gas falls below 90% of its first entropy, no step is repeated, and the heat stays within 0.3% of the exact one, near the plane within 1.3%.

## What this does not show

- Which of the two programs has the better halos. The true answer at this resolution is not known. Only the energy equation decides here, and it holds in one of them.
- Shocks after the fold. Their [profile](../../shock/HALF.md) failed its limits three times and stays open.
- Gas that cools or forms stars.

## Run it again

```sh
patch -p1 < no-work.patch && cargo build --release -p galaxy-sim --example cosmic-box
cosmic-box gas ...    # as for angled-64
python3 ../../arepo/compare.py rows/no-work-64.json a-1.0000.bin snap_139.hdf5
```

AREPO ran again from the same first state and with the same settings as in the [comparison](../../arepo/README.md), with 140 snapshots instead of a few. Its last state gives the same numbers as before.
Final states, not in the repository, SHA-256: this program without the work, 64³ `09ac331a3fb5bb635bbc60f17b0eed46f6b2bdee67c1b9b59c16c30e808d4251`, AREPO 64³ `68078c1912da1174fa714bdb9db67fde5e097c8c5af3b348f0f0f2b315883073`.
