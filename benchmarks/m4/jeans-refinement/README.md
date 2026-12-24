# Splitting and merging cells in a nonlinear gravitational wave: results

[PROTOCOL.md](PROTOCOL.md) fixes the cases and limits. The rows are in `rows/`.
**All three cases and the steps check pass.**

Cells split where a growing gravitational wave compresses the gas and merge
behind it. At 32³ the largest wave error is 1.51% (limit 2%). The total energy
changes by at most 0.133% of the potential energy released (limit 2%). All
errors fall with order 1.88 or better (limit 1.8). The particle velocity is the
closest to that limit.

Where the wave streams across the sites, 8,735 splits and 2,891 merges in the
magnetic case change every wave error by less than 4% compared with the same cells
without edits. The only error that grows there is that of the field, by 3.3%.
The runs end with more cells than they started with, so this is no gain at equal
cost.

Revision `c4d86e36`, one executable for all runs, 24 or 70 threads of one
process. Errors are L1 differences from the one-dimensional reference over the
L1 size of its wave. `Energy` is the change of the total energy over that of the
potential energy. `kept` is the control without edits.

<!-- replay: python3 summary.py rows -->

| Wave | Sites | Mesh | N | Intervals | Density | Velocity | Pressure | Field | Displacement | Particle velocity | Energy | Splits | Merges | Cells |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| gas | through | adaptive | 8 | 32 | 29.247% | 24.982% | 29.939% | 0.000% | 5.990% | 13.796% | 6.178% | 106 | 31 | 587 |
| gas | through | adaptive | 16 | 64 | 7.074% | 6.546% | 7.438% | 0.000% | 1.608% | 3.879% | 0.849% | 1079 | 378 | 4797 |
| gas | through | adaptive | 32 | 128 | 1.337% | 1.506% | 1.423% | 0.000% | 0.400% | 0.987% | 0.133% | 8783 | 2899 | 38652 |
| gas | through | kept | 32 | 128 | 1.365% | 1.528% | 1.458% | 0.000% | 0.408% | 1.009% | 0.151% | 0 | 0 | 32768 |
| magnetic | flow | adaptive | 8 | 32 | 22.077% | 22.040% | 23.275% | 19.867% | 5.723% | 13.085% | 4.197% | 42 | 8 | 546 |
| magnetic | flow | adaptive | 16 | 64 | 5.357% | 5.711% | 5.716% | 4.823% | 1.554% | 3.725% | 0.498% | 385 | 4 | 4477 |
| magnetic | flow | adaptive | 32 | 128 | 1.067% | 1.381% | 1.139% | 1.002% | 0.393% | 0.966% | 0.092% | 2859 | 78 | 35549 |
| magnetic | flow | kept | 32 | 128 | 1.085% | 1.374% | 1.159% | 0.998% | 0.397% | 0.977% | 0.092% | 0 | 0 | 32768 |
| magnetic | through | adaptive | 8 | 32 | 29.309% | 25.840% | 30.742% | 25.319% | 5.987% | 13.793% | 6.118% | 106 | 31 | 587 |
| magnetic | through | adaptive | 16 | 64 | 7.068% | 6.601% | 7.538% | 6.138% | 1.606% | 3.873% | 0.830% | 1071 | 367 | 4800 |
| magnetic | through | adaptive | 16 | 128 | 7.070% | 6.600% | 7.545% | 6.140% | 1.604% | 3.873% | 0.829% | 1134 | 427 | 4803 |
| magnetic | through | adaptive | 32 | 128 | 1.338% | 1.512% | 1.441% | 1.237% | 0.400% | 0.985% | 0.131% | 8735 | 2891 | 38612 |
| magnetic | through | kept | 16 | 64 | 7.039% | 6.680% | 7.327% | 6.072% | 1.626% | 3.929% | 0.865% | 0 | 0 | 4096 |
| magnetic | through | kept | 32 | 128 | 1.374% | 1.536% | 1.455% | 1.198% | 0.407% | 1.007% | 0.148% | 0 | 0 | 32768 |

```text
magnetic through
  density: order 2.227, finest 1.338%, over the kept mesh 0.974
  velocity: order 2.048, finest 1.512%, over the kept mesh 0.984
  pressure: order 2.208, finest 1.441%, over the kept mesh 0.991
  field: order 2.178, finest 1.237%, over the kept mesh 1.033
  displacement: order 1.953, finest 0.400%, over the kept mesh 0.982
  particle velocity: order 1.904, finest 0.985%, over the kept mesh 0.977
  energy: order 2.775, finest 0.131%, over the kept mesh 0.884
  8³: splits and merges per quarter 34+0, 21+3, 20+9, 31+19
  16³: splits and merges per quarter 277+0, 163+21, 254+102, 377+244
  32³: splits and merges per quarter 2409+26, 1410+198, 2015+801, 2901+1866
VERDICT pass

gas through
  density: order 2.226, finest 1.337%, over the kept mesh 0.979
  velocity: order 2.026, finest 1.506%, over the kept mesh 0.986
  pressure: order 2.197, finest 1.423%, over the kept mesh 0.976
  displacement: order 1.952, finest 0.400%, over the kept mesh 0.982
  particle velocity: order 1.903, finest 0.987%, over the kept mesh 0.977
  energy: order 2.768, finest 0.133%, over the kept mesh 0.885
  8³: splits and merges per quarter 34+0, 21+3, 20+10, 31+18
  16³: splits and merges per quarter 277+0, 162+21, 257+101, 383+256
  32³: splits and merges per quarter 2411+26, 1412+202, 2021+801, 2939+1870
VERDICT pass

magnetic flow
  density: order 2.185, finest 1.067%, over the kept mesh 0.984
  velocity: order 1.998, finest 1.381%, over the kept mesh 1.005
  pressure: order 2.177, finest 1.139%, over the kept mesh 0.983
  field: order 2.155, finest 1.002%, over the kept mesh 1.004
  displacement: order 1.932, finest 0.393%, over the kept mesh 0.990
  particle velocity: order 1.880, finest 0.966%, over the kept mesh 0.988
  energy: order 2.757, finest 0.092%, over the kept mesh 0.996
  8³: splits and merges per quarter 22+0, 6+0, 2+0, 12+8
  16³: splits and merges per quarter 198+0, 34+0, 55+0, 98+4
  32³: splits and merges per quarter 1525+0, 186+0, 394+28, 754+50
VERDICT pass

STEPS largest change 0.17% (displacement) pass
```

## What this does not show

- Mesh and edits are shared by threads of one process. The
  distributed half of the roadmap item is tested separately, with individual
  clocks and cells that change owners.
- The gas density stays below 1.44 times the mean. Collapse, shocks, expansion and short-range
  tree forces are not tested.
- The errors match those of the control. The run does not show that refinement
  improves this smooth wave.
