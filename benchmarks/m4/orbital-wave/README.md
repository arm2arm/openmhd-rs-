# Magnetic waves in a sheared orbit: results

[PROTOCOL.md](PROTOCOL.md) fixes the cases and limits. The rows are in `rows/`.
**All three cases and the steps check pass.**

The magnetorotational instability grows at the right rate on irregular moving
cells. At 32³ the mean growth rate is 0.7494 on both meshes, against 0.7500 in
theory (limit 0.5%). The four errors of the growing wave are below 0.1% (limit
0.5%). The stable wave is accurate to 1.62% (limit 3%), decays slightly and never
exceeds the exact amplitude. All errors fall with order 2.5 or better (limit 1.8).

Up to 57,656 faces appeared during a 32³ run, so the mesh changed its neighbours
throughout. Halving the intervals at 16³ changes no error by more than 0.27%.

The test covers the linear stage of waves that do not vary along the orbit.
[What a pass would not show](PROTOCOL.md#what-a-pass-would-not-show) lists the
rest. The [adaptive slab](../magnetic-collapse/README.md) and the [full-period
waves](../../m2/deforming-ladder/c4/README.md) subsequently passed. This closes
the scoped M4 item on 26 December 2026. It leaves magnetic shear boundaries,
turbulent saturation and rotating collapse outside the tested scope.

Revision `410975d7`, one executable for all runs. Errors are L1 differences of
the cell averages over the L1 size of the exact velocity or field wave.

<!-- replay: python3 summary.py rows -->

| Waves | Cells | N | Intervals | Radial velocity | Azimuthal velocity | Radial field | Azimuthal field | Growth rate | Exact | New faces | Seconds |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | flow | 8 | 96 | 4.972% | 5.110% | 5.102% | 4.523% | 0.7142 | 0.7500 | 199 | 160 |
| 1 | flow | 16 | 192 | 0.674% | 0.667% | 0.665% | 0.617% | 0.7454 | 0.7500 | 2210 | 1039 |
| 1 | flow | 32 | 384 | 0.089% | 0.094% | 0.088% | 0.087% | 0.7494 | 0.7500 | 26128 | 12392 |
| 1 | through | 8 | 96 | 4.915% | 4.686% | 4.687% | 4.175% | 0.7169 | 0.7500 | 857 | 198 |
| 1 | through | 16 | 192 | 0.666% | 0.628% | 0.615% | 0.577% | 0.7457 | 0.7500 | 7185 | 1060 |
| 1 | through | 16 | 384 | 0.665% | 0.627% | 0.613% | 0.576% | 0.7458 | 0.7500 | 7187 | 2020 |
| 1 | through | 32 | 384 | 0.090% | 0.096% | 0.083% | 0.082% | 0.7494 | 0.7500 | 57656 | 13926 |
| 2 | through | 8 | 96 | 24.605% | 49.595% | 56.604% | 24.575% | – | – | 857 | 195 |
| 2 | through | 16 | 192 | 5.376% | 10.702% | 11.775% | 4.743% | – | – | 7185 | 1036 |
| 2 | through | 32 | 384 | 0.752% | 1.506% | 1.618% | 0.566% | – | – | 57656 | 14213 |

```text
1 through
  radial velocity: order 2.888, finest 0.090%
  azimuthal velocity: order 2.808, finest 0.096%
  radial field: order 2.912, finest 0.083%
  azimuthal field: order 2.832, finest 0.082%
  growth rate over the exact one 0.99926
VERDICT pass

1 flow
  radial velocity: order 2.900, finest 0.089%
  azimuthal velocity: order 2.881, finest 0.094%
  radial field: order 2.927, finest 0.088%
  azimuthal field: order 2.850, finest 0.087%
  growth rate over the exact one 0.99919
VERDICT pass

2 through
  radial velocity: order 2.516, finest 0.752%
  azimuthal velocity: order 2.521, finest 1.506%
  radial field: order 2.564, finest 1.618%
  azimuthal field: order 2.720, finest 0.566%
  largest velocity over the exact one 0.9851
  largest field over the exact one 0.9913
VERDICT pass

STEPS largest change 0.27% pass
```
