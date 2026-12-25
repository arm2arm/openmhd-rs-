# Local MHD monotone-selector reruns

The solver at 9770fd00 ran the original 48-workflow matrix and the separate 32-workflow step-halving matrix. All five original wave-ladder failures on 08a8b196 remain in the historical record.
[Original verdicts](RESULTS.md) · [Rerun evidence](evidence/reana-short-9770fd00.json) · [Step-halving evidence](evidence/reana-halving-9770fd00.json)

## Physical checks

Endpoint discrepancies are volume-weighted normalized L1 values. The wave rows give the worst observed difference across families and levels.

<!-- replay: python3 tables.py rerun-fields -->

| Comparison | Density | Pressure | Velocity | Magnetic field | Limit for each | Fields |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Frozen waves | 8.541e-06 | 0.0001231 | 0.0001077 | 3.224e-05 | 0.005 | pass |
| Step-halving waves | 3.901e-07 | 3.197e-06 | 6.176e-06 | 2.852e-06 | 0.005 | pass |
| mixed-blast-16-fixed | 8.14e-06 | 0.0006409 | 7.936e-05 | 9.08e-06 | 0.02 | pass |
| mixed-vortex-16-fixed | 1.151e-05 | 2.017e-05 | 1.683e-05 | 1.865e-05 | 0.02 | pass |
| mixed-vortex-16-rigid-rest | 1.149e-05 | 2.022e-05 | 1.71e-05 | 2.087e-05 | 0.02 | pass |
| mixed-vortex-32-fixed | 8.977e-07 | 1.711e-06 | 1.412e-06 | 1.448e-06 | 0.02 | pass |
| mixed-vortex-32-rigid-rest | 1.004e-06 | 2.019e-06 | 1.691e-06 | 1.802e-06 | 0.02 | pass |
| single-vortex-8-fixed | 0 | 0 | 0 | 0 | 0 | pass |
| single-vortex-8-rigid-rest | 0 | 0 | 0 | 0 | 0 | pass |

The minimum local stage density was 0.1707 and pressure was 0.08734. The largest normalized gas and entropy residuals were 2.27e-13 and 3.949e-15, respectively, against the 1e-10 limits.

| Restart | Cut event | One Rayon worker | Four Rayon workers |
| --- | ---: | --- | --- |
| restart-mixed-blast-16-fixed | 2 | byte-identical | byte-identical |
| restart-mixed-vortex-16-rigid-rest | 2 | byte-identical | byte-identical |

With the flag omitted, all 29 controls were byte-identical to pinned main. The matrix covers the M1 defaults and problem cases, the C02 waves, the C03 fixed, rigid and boost fixtures, and projected-initial controls.
The fixed and rigid-rest 8³ vortex prefixes were also byte-identical with dual energy enabled and local stepping omitted.
[Switch-off evidence](evidence/switch-off-9770fd00.json) · [Dual-energy prefixes](evidence/switch-off-dual-prefix-9770fd00.json)

## Wave ladder verdicts

The original magnetic criterion is preserved. The step-halving matrix additionally checks every accepted event against the common clock and records each retry.

<!-- replay: python3 tables.py rerun-waves -->

| Family | Original on 08a8b196 | Original rerun | Step-halving clock | Step-halving B initial → quarter | Step-halving verdict |
| --- | --- | --- | --- | ---: | --- |
| standing-16-fixed | pass | fail | pass | 5.852e-08 → 3.579e-09 | pass |
| standing-16-rigid | fail | pass | pass | 3.422e-07 → 2.123e-08 | pass |
| standing-8-fixed | pass | fail | pass | 1.821e-07 → 1.12e-08 | pass |
| standing-8-rigid | fail | fail | pass | 2.84e-07 → 1.757e-08 | pass |
| travelling-16-fixed | fail | fail | pass | 9.437e-07 → 5.785e-08 | pass |
| travelling-16-rigid | fail | pass | pass | 2.852e-06 → 1.751e-07 | pass |
| travelling-8-fixed | pass | pass | pass | 3.409e-07 → 2.097e-08 | pass |
| travelling-8-rigid | fail | fail | pass | 1.132e-06 → 6.96e-08 | pass |

## Mac timings

Each median uses three runs. The same-cap synchronized control starts at
the normal CFL and halves rejected trials. The timing evidence also gives
the finely capped global reference and the original unguarded control.
[Timings, binary SHA-256 and face counts](evidence/mac-timings-9770fd00.json)

<!-- replay: python3 tables.py rerun-timings -->

| Case | Rayon workers | Local wall s | Global same-cap wall s | Wall speedup | Mixed-face posts |
| --- | ---: | ---: | ---: | ---: | ---: |
| 16³ blast | 1 | 1.944 | 3.635 | 1.87 | 2496 |
| 16³ blast | 4 | 0.7537 | 1.633 | 2.167 | 2496 |
| 16³ blast | 8 | 0.5956 | 1.374 | 2.308 | 2496 |
| 16³ blast | 16 | 0.6445 | 1.535 | 2.382 | 2496 |
| 32³ vortex | 1 | 28.54 | 37.25 | 1.305 | 1432 |
| 32³ vortex | 4 | 11.65 | 19.06 | 1.636 | 1432 |
| 32³ vortex | 8 | 8.071 | 15.28 | 1.894 | 1432 |
| 32³ vortex | 16 | 7.68 | 14.88 | 1.938 | 1432 |

Newton job 1610 extrapolates to 10.44 node-hours across the two 48-core runs. The estimate uses the measured simulated time and solver wall time in the first 32 events per motion.
[Recalibration inputs and measurements](evidence/newton-profile-9770fd00.json)
