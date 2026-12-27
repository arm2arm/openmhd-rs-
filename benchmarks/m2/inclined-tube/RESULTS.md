# Short advection of the inclined tube

The [registered controls](PROTOCOL.md) passed for the 16 × 16 × 32
periodic box. Two Rust tests and five Python tests passed before the
seed and its independent review. The three REANA trajectories each ran
64 steps, covering one sixteenth of the time in the published comparison.
All 128 predictor and corrector stages per run retained positive density
and pressure. This does not establish accuracy through a crossing or
across resolutions.

The discrete initial magnetic energy was only **84.95%** of the analytic
continuum value. The ratios below use that discrete initial state. Axial
leakage divides mean absolute axial field by the initial RMS field.
The translation error divides the mean vector difference by 10⁻³.

| Mesh at t = 1/16 | Energy ratio | Axial leakage | Translation error |
| --- | ---: | ---: | ---: |
| Fixed | 0.999782951 | 0.000510385 | 0.00517066 |
| Comoving | 0.999999740 | 0.000000455 | 0.000000752 |
| Joint boost | 0.999782951 | 0.000510385 | 0.00517066 |

The fixed and boosted fields differed by 5.44 × 10⁻¹⁵ in the same units.
Agreement under this boost coexists with an error relative to translation.
The final fixed-grid RMS divergences were 9.94 × 10⁻⁵, 9.94 × 10⁻⁵
and 1.76 × 10⁻⁴ in field per code length, from the least-squares trace,
arithmetic faces and limited face traces respectively.

## Replay

The [receipts](rows/provenance.json) give source and binary identities,
each command and both archived and uncompressed hashes. Reproduce the
[seed](seed.json) and [full short comparison](summary.json) from this
directory with

```sh
python3 -B check.py rows/seed.txt.gz
python3 -B check.py rows/seed.txt.gz rows/fixed.txt.gz rows/comoving.txt.gz rows/boost.txt.gz
```
