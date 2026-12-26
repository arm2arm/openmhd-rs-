# Linear gravitational instability on the affine sheet

All 21 histories passed the [registered adiabatic comparison](PROTOCOL.md).
Five independent reducer tests passed before the numerical jobs. The 14
axisymmetric runs passed before the seven leading waves started. Each
case ran on REANA with one CPU and 1 GiB. See the [run receipts](rows/provenance.json)
for the source revision, binary and individual output hashes.

At 64² the largest relative growth or frequency error was 0.267%.
The hydrodynamic and magnetic leading waves had relative mode errors
of 0.759% and 0.809%. In the magnetic wave the independent arithmetic
face divergence fell from 6.21 × 10⁻⁷ to 1.70 × 10⁻⁸ under refinement.
The interpolated centred diagnostic passed its separate 10⁻¹⁰ limit.
The checkpoint before the swing reproduced the full sampled trajectory
and final state digest. This is a linear result. It cannot determine
nonlinear stress, fragmentation or sustained turbulence.

## Replay

Run `python3 -B check.py all rows` in this directory. The numbers below
are recomputed from all time samples, including both mode quadratures.
The maximum budget is the largest absolute residual in the five
conservation laws after boundary and source exchange. The gravity
column is the independent work residual. See the protocol for units.

| Case | N | Variant | Measured rate | Theory | Mode error | Outside mode | Max budget | Max gravity residual | Max h face divergence | Budgets and extrema |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| grow625 | 16 | standard | 1.0819150 | 1.0954451 | 0.028965 | 5.419e-05 | 2.84e-14 | 1.36e-13 | 0 | pass |
| grow625 | 32 | standard | 1.0939711 | 1.0954451 | 0.0048743 | 6.3422e-05 | 2.84e-14 | 1.91e-14 | 0 | pass |
| grow625 | 64 | standard | 1.0952995 | 1.0954451 | 0.0010592 | 6.4953e-05 | 2.84e-14 | 2.43e-15 | 0 | pass |
| grow800 | 16 | standard | 0.6871497 | 0.7071068 | 0.035193 | 2.0679e-05 | 2.84e-14 | 4.85e-15 | 0 | pass |
| grow800 | 32 | standard | 0.7042984 | 0.7071068 | 0.0058047 | 2.5245e-05 | 5.68e-14 | 7.9e-16 | 0 | pass |
| grow800 | 64 | standard | 0.7066667 | 0.7071068 | 0.0011507 | 2.6103e-05 | 2.84e-14 | 1.02e-16 | 0 | pass |
| wave1250 | 16 | standard | 0.6698553 | 0.6324555 | 0.32308 | 2.4417e-05 | 5.68e-14 | 1.18e-15 | 0 | pass |
| wave1250 | 32 | standard | 0.6395359 | 0.6324555 | 0.056856 | 2.0518e-05 | 5.68e-14 | 1.07e-16 | 0 | pass |
| wave1250 | 64 | standard | 0.6341440 | 0.6324555 | 0.011804 | 1.9581e-05 | 2.84e-14 | 1.26e-17 | 0 | pass |
| wave2000 | 16 | standard | 1.0284872 | 1.0000000 | 0.15825 | 3.3428e-05 | 5.68e-14 | 3.57e-15 | 0 | pass |
| wave2000 | 32 | standard | 1.0063156 | 1.0000000 | 0.033938 | 3.3862e-05 | 2.84e-14 | 4.02e-16 | 0 | pass |
| wave2000 | 64 | standard | 1.0014741 | 1.0000000 | 0.0079939 | 3.3236e-05 | 5.68e-14 | 4.93e-17 | 0 | pass |
| grow800 | 32 | half | 0.7042984 | 0.7071068 | 0.0058047 | 2.5245e-05 | 8.53e-14 | 9.85e-17 | 0 | pass |
| grow800 | 32 | boost | 0.7042984 | 0.7071068 | 0.0058047 | 2.5245e-05 | 2.84e-14 | 7.9e-16 | 0 | pass |

- grow625, order 2.387, relative rate error 0.00013291, pass.
- grow800, order 2.467, relative rate error 0.00062232, pass.
- wave1250, order 2.387, relative rate error 0.0026697, pass.
- wave2000, order 2.154, relative rate error 0.0014741, pass.
- half, rate change 4.131e-09, pass.
- boost, rate change 1.366e-11, pass.

| Case | N | Variant | Measured rate | Theory | Mode error | Outside mode | Max budget | Max gravity residual | Max h face divergence | Budgets and extrema |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| swing | 16 | standard | — | — | 0.173 | 1.7092e-05 | 2.84e-14 | 2.67e-14 | 0 | pass |
| swing | 32 | standard | — | — | 0.036554 | 2.731e-05 | 2.84e-14 | 2.61e-15 | 0 | pass |
| swing | 64 | standard | — | — | 0.0075907 | 3.14e-05 | 2.84e-14 | 3.6e-16 | 0 | pass |
| magnetic | 16 | standard | — | — | 0.17383 | 1.5509e-05 | 2.84e-14 | 3.78e-14 | 6.21e-07 | pass |
| magnetic | 32 | standard | — | — | 0.037976 | 2.381e-05 | 2.84e-14 | 3.14e-15 | 1.23e-07 | pass |
| magnetic | 64 | standard | — | — | 0.0080856 | 2.6911e-05 | 2.84e-14 | 2.95e-16 | 1.7e-08 | pass |
| magnetic | 32 | restart | — | — | 0.037976 | 2.381e-05 | 2.84e-14 | 3.14e-15 | 1.23e-07 | pass |

- swing, order 2.255, pass.
- magnetic, order 2.213, pass.
- Magnetic restart pass.
