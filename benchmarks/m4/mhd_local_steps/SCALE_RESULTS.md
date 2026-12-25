# Frozen 64³ vortex endpoint checks

Both Newton jobs reached `t=1` with the projected-initial, dual-energy and local-step profiles. Fixed and rigid-rest met every frozen local-to-global field and spectrum limit. For both motions, the local and archived global runs independently fail all twelve field limits and the spectrum limit against CT128.

[Original freeze](FREEZE.md) · [Short reruns](RERUNS.md) · [Fixed evidence](evidence/newton-scale-9770fd00-fixed.json) · [Rigid-rest evidence](evidence/newton-scale-9770fd00-rigid-rest.json)

## Local versus archived global

The entries are the registered absolute volume-weighted L1 norms on the common 16³ grid, with the original C03 spectrum norm and field limits. The local cap was `1/384` and the archived global cap was `1/6144`.

<!-- replay: python3 tables.py endpoint -->

| Field or spectrum | Fixed | Rigid-rest | Frozen limit | Both |
| --- | ---: | ---: | ---: | --- |
| dens | 1.20487e-06 | 5.81936e-06 | 0.0122581 | pass |
| mom1 | 1.08909e-06 | 5.95821e-06 | 0.0149689 | pass |
| mom2 | 1.18542e-06 | 6.68893e-06 | 0.0169064 | pass |
| mom3 | 6.45535e-07 | 3.61445e-06 | 0.00767558 | pass |
| Etot | 2.56169e-06 | 1.04997e-05 | 0.0180414 | pass |
| press | 1.40704e-06 | 6.43942e-06 | 0.0144384 | pass |
| Bcc1 | 1.55317e-06 | 1.00987e-05 | 0.0322852 | pass |
| Bcc2 | 1.52913e-06 | 1.06758e-05 | 0.032242 | pass |
| Bcc3 | 7.73774e-07 | 5.5487e-06 | 0.0135005 | pass |
| magnetic_energy | 4.9959e-07 | 2.91625e-06 | 0.00966129 | pass |
| gas_energy | 2.32773e-06 | 1.00444e-05 | 0.019951 | pass |
| magnetic_vector | 2.62793e-06 | 1.79111e-05 | 0.0538746 | pass |
| spectrum | 1.14652e-07 | 8.08031e-07 | 0.00333395 | pass |

## Positivity, conservation and magnetic diagnostics

<!-- replay: python3 tables.py diagnostics -->

| Measurement | Fixed | Rigid-rest | Frozen limit |
| --- | ---: | ---: | ---: |
| Minimum stage density | 0.0288498 | 0.0287456 | >0 |
| Minimum stage pressure | 0.00411362 | 0.00404317 | >0 |
| Maximum corrected gas-budget residual | 6.9547e-12 | 6.94101e-12 | 1e-10 |
| Maximum deferred entropy-budget residual | 5.95708e-14 | 4.30174e-14 | 1e-10 |
| Maximum raw energy residual, including injection | 0.000147743 | 0.00109676 | 1e-10 |
| Accepted closure energy injection | 5.22415e-05 | 0.000427586 | record |
| Maximum reported projection residual | 9.66596e-13 | 1.00498e-12 | 1e-9 |
| Local terminal limited-face divergence RMS | 0.0169145 | 0.0170679 | 0.1 |
| Global terminal limited-face divergence RMS | 0.0169155 | 0.0170848 | 0.1 |
| Local terminal normalized guide-field mean error | 6.10597e-19 | 8.93689e-19 | 1e-9 |
| Local terminal unit-volume error | 0 | 0 | 1e-12 |

Raw energy exceeds the frozen budget with the registered entropy injection included. The corrected conservation budget subtracts accepted injection. The solver uses stationary geometry in both calculation charts, with zero swept volume and zero cell volume change. The local trace records stage positivity, gas budgets and emitted projection residuals. The synchronized path records its gas budget at accepted endpoints. The local guide-field mean measurement uses the terminal snapshot.

## Clock and runtime

<!-- replay: python3 tables.py clock -->

| Motion | Newton job | Wall time | Solver s | Syncs | Mixed syncs | Mixed posts in synchronized intervals | Rejected trials |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| fixed | 1611 | 4:55:01 | 17649.48 | 4634 | 18 | 2400 | 4657 |
| rigid-rest | 1612 | 5:02:24 | 18092.38 | 4724 | 15 | 4084 | 4803 |

The calibrated expectation was 10.44 node-hours. Actual elapsed time on the two exclusive 48-core nodes was 9.96 node-hours. The archived 32-core to current 48-core wall-time ratios were 0.967 for fixed and 0.979 for rigid-rest. The 64³ ratios use different thread counts and caps. The matched short timing protocol and speedups are in the rerun report. The clock evidence separately records emitted partial events and any later rollbacks.

## Independent CT128 verdicts

<!-- replay: python3 tables.py reference -->

| Measurement | Fixed local | Fixed global | Rigid-rest local | Rigid-rest global | Frozen limit |
| --- | ---: | ---: | ---: | ---: | ---: |
| dens | 0.0146869 (fail) | 0.0146872 (fail) | 0.0150163 (fail) | 0.0150169 (fail) | 0.0122581 |
| mom1 | 0.0191525 (fail) | 0.0191527 (fail) | 0.0195929 (fail) | 0.0195933 (fail) | 0.0149689 |
| mom2 | 0.018795 (fail) | 0.0187953 (fail) | 0.0191946 (fail) | 0.0191955 (fail) | 0.0169064 |
| mom3 | 0.00903452 (fail) | 0.00903461 (fail) | 0.00922846 (fail) | 0.00922868 (fail) | 0.00767558 |
| Etot | 0.0227309 (fail) | 0.0227316 (fail) | 0.0233426 (fail) | 0.0233427 (fail) | 0.0180414 |
| press | 0.0159455 (fail) | 0.0159458 (fail) | 0.016342 (fail) | 0.0163425 (fail) | 0.0144384 |
| Bcc1 | 0.0434611 (fail) | 0.0434615 (fail) | 0.044566 (fail) | 0.0445671 (fail) | 0.0322852 |
| Bcc2 | 0.037262 (fail) | 0.0372623 (fail) | 0.0384066 (fail) | 0.0384082 (fail) | 0.032242 |
| Bcc3 | 0.0166211 (fail) | 0.0166212 (fail) | 0.0171603 (fail) | 0.0171604 (fail) | 0.0135005 |
| magnetic_energy | 0.010549 (fail) | 0.010549 (fail) | 0.0107901 (fail) | 0.0107904 (fail) | 0.00966129 |
| gas_energy | 0.0247649 (fail) | 0.0247654 (fail) | 0.0254531 (fail) | 0.025453 (fail) | 0.019951 |
| magnetic_vector | 0.0675157 (fail) | 0.0675164 (fail) | 0.0694265 (fail) | 0.0694284 (fail) | 0.0538746 |
| spectrum | 0.00506292 (fail) | 0.00506302 (fail) | 0.00526598 (fail) | 0.00526675 (fail) | 0.00333395 |

All comparisons use checksum-verified traces and the pinned CT table. These endpoint outcomes leave the original short wave refinement verdicts and the original C03 scientific verdicts in the record.
