# Individual clocks and changing owners in a gravitational wave: results

[PROTOCOL.md](PROTOCOL.md) fixes the cases and limits. The rows are in `rows/`.
**Both cases, the processes check and the steps check pass.**

Cells keep their own time steps while their neighbours change, cells split and
merge, gravity kicks them at two rates and they move between processes. With 67%
to 75% of the cell steps, every wave error at 32³ is within 0.6% of its value
with equal clocks (limit 10%). The largest error is 1.51% (limit 2%), and all
fall with order 1.88 or better (limit 1.8).

- **Neighbours.** At 32³ about 14,500 faces appeared or vanished next to a
  waiting cell in `through`, and about 23,700 in `flow`, spread over all quarters.
- **Owners.** On eight processes 191,436 cells changed owners, and 84,663 of them
  carried collected fluxes. One, two and four processes end in the same state, bit
  for bit, at 16³.
- **No time is saved.** The magnetic solve is global and runs on the finest step.
  [COST.md](../moving-bins/COST.md) explains why.

`flow` at 32³ ran on two processes. An earlier attempt on eight was stopped after
14 of 64 intervals and an earlier one of `through` before its end. Neither is
used here.

Revision `f9e830e2`, one executable for all runs. `Cell steps` is relative to
equal clocks. `Restarts` counts half intervals that started again. `Handed over`
counts cells that changed their process, and `Waiting` those of them that held
fluxes.

<!-- replay: python3 summary.py rows ../jeans-refinement/rows -->

| Sites | N | Intervals | Processes | Density | Velocity | Pressure | Field | Displacement | Particle velocity | Energy | Cell steps | Restarts | Handed over | Waiting |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| flow | 8 | 16 | 2 | 22.014% | 22.019% | 23.183% | 19.813% | 5.730% | 13.090% | 4.197% | 75.7% | 0 | 273 | 119 |
| flow | 16 | 32 | 2 | 5.362% | 5.708% | 5.722% | 4.826% | 1.555% | 3.725% | 0.501% | 70.6% | 0 | 2258 | 1037 |
| flow | 32 | 64 | 2 | 1.068% | 1.380% | 1.139% | 1.002% | 0.394% | 0.966% | 0.093% | 67.0% | 32 | 17044 | 8022 |
| through | 8 | 16 | 2 | 29.229% | 25.744% | 30.564% | 25.401% | 5.987% | 13.784% | 6.091% | 75.8% | 0 | 35 | 7 |
| through | 16 | 32 | 1 | 7.045% | 6.583% | 7.501% | 6.128% | 1.607% | 3.870% | 0.831% | 75.3% | 0 | 0 | 0 |
| through | 16 | 32 | 2 | 7.045% | 6.583% | 7.501% | 6.128% | 1.607% | 3.870% | 0.831% | 75.3% | 0 | 283 | 38 |
| through | 16 | 32 | 4 | 7.045% | 6.583% | 7.501% | 6.128% | 1.607% | 3.870% | 0.831% | 75.3% | 0 | 726 | 136 |
| through | 16 | 64 | 2 | 7.056% | 6.593% | 7.526% | 6.127% | 1.603% | 3.871% | 0.827% | 69.2% | 51 | 777 | 133 |
| through | 32 | 64 | 8 | 1.334% | 1.507% | 1.436% | 1.230% | 0.400% | 0.984% | 0.132% | 75.2% | 0 | 191436 | 84663 |

```text
through
  density: order 2.227, finest 1.334%, over equal clocks 0.997
  velocity: order 2.047, finest 1.507%, over equal clocks 0.996
  pressure: order 2.206, finest 1.436%, over equal clocks 0.997
  field: order 2.184, finest 1.230%, over equal clocks 0.994
  displacement: order 1.952, finest 0.400%, over equal clocks 1.001
  particle velocity: order 1.904, finest 0.984%, over equal clocks 1.000
  energy: order 2.762, finest 0.132%, over equal clocks 1.014
  8³: 75.8% of the cell steps, per quarter [68, 69, 47, 71] faces changed next to waiting cells and [6, 0, 0, 1] waiting cells changed owners
  16³: 75.3% of the cell steps, per quarter [488, 470, 485, 430] faces changed next to waiting cells and [4, 13, 47, 72] waiting cells changed owners
  32³: 75.2% of the cell steps, per quarter [3714, 3806, 3609, 3349] faces changed next to waiting cells and [12438, 20510, 25935, 25780] waiting cells changed owners
VERDICT pass

flow
  density: order 2.183, finest 1.068%, over equal clocks 1.000
  velocity: order 1.998, finest 1.380%, over equal clocks 0.999
  pressure: order 2.174, finest 1.139%, over equal clocks 1.000
  field: order 2.153, finest 1.002%, over equal clocks 1.000
  displacement: order 1.932, finest 0.394%, over equal clocks 1.001
  particle velocity: order 1.880, finest 0.966%, over equal clocks 1.000
  energy: order 2.751, finest 0.093%, over equal clocks 1.009
  8³: 75.7% of the cell steps, per quarter [44, 60, 61, 68] faces changed next to waiting cells and [43, 12, 55, 9] waiting cells changed owners
  16³: 70.6% of the cell steps, per quarter [454, 629, 789, 826] faces changed next to waiting cells and [222, 231, 322, 262] waiting cells changed owners
  32³: 67.0% of the cell steps, per quarter [4753, 5758, 6361, 6867] faces changed next to waiting cells and [1684, 2263, 1618, 2457] waiting cells changed owners
VERDICT pass

PROCESSES pass
STEPS largest change 0.49% (energy) pass
```
