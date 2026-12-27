# How much heat does a common impulse add?

All 24 [registered cases](PROTOCOL.md) reached a = 0.2511959383.
The two histories at each setting covered the same expansion interval.
The independent reconstruction passed the momentum, work, energy,
pressure and entropy checks at all 36 step boundaries. The smallest
K/K₀ was 0.9999999999999988. Peak CFL was 0.2671 or less. These are
short, softened, one-dimensional layer tests in a periodic cube.

The smallest admissible common scale lay between 0.5000 and 0.5077.
In one interval it approximately halves the added heat. Over two
half intervals the first full exchange raises entropy enough that
the second step has a much smaller deficit. With the scaled rule
the second exchange still dissipates appreciable energy. Accordingly
one must compare at equal endpoints, including both impulses.

Each heat entry below is the sum of exchange heat divided by the
initial thermal energy, in parts per million. The last two columns
divide scaled heat by the summed pre-exchange deficits along that
same history. They include no heat from gravitational kicks.

| Reconstruction | Side | Full, 1 step | Full, 2 steps | Scaled, 1 step | Scaled, 2 steps | Heat / deficit, 1 | Heat / deficit, 2 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Drift | 8 | 139.11 | 70.77 | 69.56 | 67.45 | 1.344 | 1.425 |
| Drift | 16 | 1142.50 | 575.72 | 580.69 | 548.19 | 1.961 | 1.950 |
| Drift | 32 | 284.10 | 140.91 | 144.39 | 128.10 | 1.724 | 1.716 |
| Limited linear | 8 | 187.46 | 94.04 | 93.73 | 91.59 | 1.189 | 1.215 |
| Limited linear | 16 | 68.60 | 35.09 | 34.35 | 34.55 | 1.180 | 1.207 |
| Limited linear | 32 | 28.44 | 14.42 | 14.22 | 14.19 | 1.389 | 1.394 |

The scaled linear run at side 32 dissipates 14.19 parts per million
over two steps, of which 4.01 exceed the summed deficits. Its largest
velocity increment was 7.72 × 10⁻⁷. The corresponding Drift excess
was 53.44 parts per million. Decreasing the step changes the scaled
heat at that side by 0.27% for limited linear and 11.28% for Drift.

At the finer clock, scaled linear heating falls at both refinements.
The largest restricted entropy difference falls from 5.304 × 10⁻⁴
to 2.717 × 10⁻⁴. The density difference rises from 3.45 × 10⁻⁶
to 7.64 × 10⁻⁶. Drift heating peaks at the middle grid. These
observations do not establish convergence of the state or the
dissipation. The earlier entropy failures with the unmodified solver
remain. No longer shock history or common 3D potential is released.

## Replay

The [receipts](rows/provenance.json) cover twelve Rust checks and
24 trajectories at `1a2febd6b5` and five independent reader tests
from `4c1f85ef`, all on REANA. The [report](results.json) includes
the local minimum, central entropy, scale and integrated heating for
each interval, plus the profile changes for each clock, grid and rule.
The reader compares the first step to the [earlier records](../entropy-viscosity/rows/).
It checks the reported CFL bound without reconstructing the wave speeds.

```sh
python3 -B archived.py | diff -u input.json -
python3 -B check_common.py rows | diff -u results.json -
```
