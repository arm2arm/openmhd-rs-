# Gravitational instability of gas and particles: results

[PROTOCOL.md](PROTOCOL.md) fixes the cases and limits. The rows are in `rows/`.
**All four cases and the steps check pass.**

Gas cells move with the gas or through a shear while they and the cold
particles attract each other. The wave grows 3.57 times, as linear theory
predicts. At 32³ the largest wave error is 0.88% (limit 2%). The total energy
changes by at most 0.064% of the potential energy released (limit 2%), and all
errors fall with order 1.86 or better (limit 1.8). The velocity order in the
gas-only cases, 1.86 and 1.87, is the closest to its limit.

Revision `caecd407`, one executable for all runs, on one node of 48 cores.
Errors are L1 differences from linear theory over the present amplitude.
`Energy` is the change of the total energy over that of the potential energy.
`Born` and `Died` count faces that appeared and vanished. `fixed` is a control
without limits.

<!-- replay: python3 summary.py rows -->

| Wave | Sites | N | Intervals | Density | Velocity | Pressure | Field | Displacement | Particle velocity | Energy | Born | Died |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| gas | fixed | 8 | 32 | 15.261% | 14.604% | 15.261% | 0.000% | 3.549% | 7.981% | 5.124% | 0 | 0 |
| gas | fixed | 16 | 64 | 3.131% | 3.880% | 3.131% | 0.000% | 0.897% | 1.997% | 0.397% | 0 | 0 |
| gas | fixed | 32 | 128 | 0.618% | 0.926% | 0.618% | 0.000% | 0.218% | 0.480% | 0.094% | 0 | 0 |
| gas | flow | 8 | 32 | 11.430% | 11.223% | 11.430% | 0.000% | 3.369% | 7.471% | 3.587% | 46 | 57 |
| gas | flow | 16 | 64 | 2.476% | 3.303% | 2.476% | 0.000% | 0.865% | 1.903% | 0.159% | 619 | 934 |
| gas | flow | 32 | 128 | 0.532% | 0.846% | 0.532% | 0.000% | 0.214% | 0.467% | 0.062% | 9295 | 14291 |
| gas | shear | 8 | 32 | 11.542% | 11.302% | 11.542% | 0.000% | 3.375% | 7.492% | 3.683% | 363 | 394 |
| gas | shear | 16 | 64 | 2.498% | 3.325% | 2.498% | 0.000% | 0.866% | 1.906% | 0.171% | 2965 | 3220 |
| gas | shear | 32 | 128 | 0.536% | 0.851% | 0.536% | 0.000% | 0.214% | 0.468% | 0.064% | 23539 | 26169 |
| magnetic | fixed | 8 | 32 | 15.458% | 15.254% | 15.465% | 13.403% | 3.550% | 7.993% | 5.075% | 0 | 0 |
| magnetic | fixed | 16 | 64 | 3.164% | 3.993% | 3.164% | 2.825% | 0.897% | 1.999% | 0.389% | 0 | 0 |
| magnetic | fixed | 32 | 128 | 0.622% | 0.941% | 0.622% | 0.579% | 0.218% | 0.480% | 0.093% | 0 | 0 |
| magnetic | flow | 8 | 32 | 11.573% | 12.582% | 11.556% | 10.727% | 3.359% | 7.461% | 3.199% | 46 | 57 |
| magnetic | flow | 16 | 64 | 2.494% | 3.517% | 2.494% | 2.367% | 0.863% | 1.901% | 0.100% | 619 | 934 |
| magnetic | flow | 16 | 128 | 2.489% | 3.515% | 2.488% | 2.361% | 0.862% | 1.900% | 0.095% | 619 | 934 |
| magnetic | flow | 32 | 128 | 0.534% | 0.874% | 0.534% | 0.519% | 0.214% | 0.467% | 0.055% | 9295 | 14291 |
| magnetic | shear | 8 | 32 | 11.631% | 12.516% | 11.610% | 10.787% | 3.364% | 7.476% | 3.308% | 363 | 394 |
| magnetic | shear | 16 | 64 | 2.507% | 3.517% | 2.507% | 2.380% | 0.864% | 1.903% | 0.115% | 2965 | 3220 |
| magnetic | shear | 32 | 128 | 0.537% | 0.876% | 0.537% | 0.521% | 0.214% | 0.467% | 0.057% | 23539 | 26169 |

```text
gas flow
  density: order 2.213, finest 0.532%
  velocity: order 1.864, finest 0.846%
  pressure: order 2.213, finest 0.532%
  displacement: order 1.988, finest 0.214%
  particle velocity: order 1.999, finest 0.467%
  energy: order 2.923, finest 0.062%
VERDICT pass

gas shear
  density: order 2.214, finest 0.536%
  velocity: order 1.866, finest 0.851%
  pressure: order 2.214, finest 0.536%
  displacement: order 1.989, finest 0.214%
  particle velocity: order 2.001, finest 0.468%
  energy: order 2.919, finest 0.064%
VERDICT pass

magnetic flow
  density: order 2.219, finest 0.534%
  velocity: order 1.924, finest 0.874%
  pressure: order 2.218, finest 0.534%
  field: order 2.185, finest 0.519%
  displacement: order 1.987, finest 0.214%
  particle velocity: order 1.999, finest 0.467%
  energy: order 2.930, finest 0.055%
VERDICT pass

magnetic shear
  density: order 2.219, finest 0.537%
  velocity: order 1.918, finest 0.876%
  pressure: order 2.217, finest 0.537%
  field: order 2.186, finest 0.521%
  displacement: order 1.988, finest 0.214%
  particle velocity: order 2.000, finest 0.467%
  energy: order 2.925, finest 0.057%
VERDICT pass

STEPS largest change 5.42% (energy) pass
```

## What this does not show

Collapse, strong contrasts, expansion, refinement and short-range tree forces
are not tested. The wave is linear, and force and gas share one clock. The
[refinement test](../jeans-refinement/PROTOCOL.md) continues at a contrast of
0.09 with cells that split and merge.
