# Gas shocks in the periodic collision

All six [Mach-two controls](PROTOCOL.md) passed their engineering
checks on 27 December 2026 UTC. On the finest grid both fronts moved
at 0.87499 compared with the analytic 0.875. The integrated profile
errors fell with grid refinement at both step settings. Halving
the step at fixed resolution sometimes increased the error.

## What the pressure profiles show

The table gives outward speed from the pressure-drop locations at
3/32 and 1/8, final displacement beyond the analytic front, and the
integrated absolute errors over [5/16,11/16]. Speeds and displacements
agree between left and right at the precision shown. The reference
includes the two discontinuities. The calculation starts with
linear velocity ramps across their neighbouring layers.

| N | Rate | Speed | Outward displacement | Density L1 | Pressure L1 | Velocity L1 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 64 | 16 | 0.876291 | 0.0019003 | 0.020269 | 0.027487 | 0.018089 |
| 64 | 32 | 0.876293 | 0.0019004 | 0.020265 | 0.027464 | 0.018090 |
| 128 | 16 | 0.874963 | 0.0009758 | 0.010936 | 0.015449 | 0.009603 |
| 128 | 32 | 0.874965 | 0.0009759 | 0.010944 | 0.015496 | 0.009600 |
| 256 | 16 | 0.874989 | 0.0004901 | 0.006991 | 0.011179 | 0.005007 |
| 256 | 32 | 0.874989 | 0.0004901 | 0.007016 | 0.011236 | 0.004994 |

At fixed rate, doubling N also halves the step. At fixed N,
doubling the rate from 16 to 32 changes the pressure error by
−2.29 × 10⁻⁵, +4.71 × 10⁻⁵ and +5.65 × 10⁻⁵ respectively.
The absolute clock differences grew on grid refinement for all
three fields. Two clocks cannot determine a temporal order.

The jump screen found compatible ranges on both sides at 22, 28
and 30 of the 32 positive sample times on the three grids, at
each rate. The other samples lacked enough layers. At the final
right front on 256 layers and rate 32 the measured density ratio
spans 2.251 to 2.351. The pressure jump predicts 2.262 to 2.329.
The squared velocity jump spans 1.210 to 1.262 against the predicted
1.216 to 1.351. Overlap is necessary and insufficient for identifying
a shock. In this control the independent exact solution supplies
the position, speed and states.

## Work and irreversible heating

The [six records](results.json) cover 21,504 steps. The largest
absolute total energy drift from the discrete start was below
9.11 × 10⁻¹⁵. Momentum stayed within 7.80 × 10⁻¹⁶ of zero.
The maximum local heat residual was below 7.40 × 10⁻¹⁸.
The smallest step entropy ratio was 0.9999999999999991. The
[reader](balance.py) also reconstructed 198 complete steps from
396 saved states. Its largest discrepancy in the predicted change
in mass-weighted log entropy was 1.09 × 10⁻¹⁶ or less.

A further comparison follows from the reference states. At 1/8
the two fronts have each processed mass 2 × 1/8. The rest of the
gas remains isentropic, including the rarefactions. The exact
mass-weighted change of log K is therefore
½ log[(19/4)/(16/7)^(5/3)] = 0.09017350.
At rate 32 the runs gave 0.09058562, 0.09051114 and 0.09034582
as N doubled. The last differs by 0.191% of the exact change.
The cumulative H in the same run was 0.111052. The total internal
energy change, which also includes reversible work, was 0.411986.

## Scope and replay

The [36 REANA records](rows/provenance.json) include 13 Rust
tests, 17 Python controls and six histories. The Linux release
used revision `16cdf7b834`. From this directory use
`python3 -B collision.py rows` to verify digests and repeat the
balance, profile and refinement calculations.

This control isolates the pressure update. It omits dark matter,
gravity, expansion and remapping. The [earlier cosmological profiles](../../shock-profile/README.md)
still have local entropy losses and no supported jump measurement.
The [pre-fold reference](../precursor/RESULTS.md) remains isentropic.
The [separate strain law](strain/RESULTS.md) completed five cases
and stopped at the iteration limit in the sixth.
A [form with closing speeds from the velocities](strain/velocity/RESULTS.md)
completed all six.
