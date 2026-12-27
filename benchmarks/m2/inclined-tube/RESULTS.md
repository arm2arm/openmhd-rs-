# Advection of the inclined tube

## Short transport control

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

### Short replay

The [receipts](rows/provenance.json) give source and binary identities,
each command and both archived and uncompressed hashes. Reproduce the
[seed](seed.json) and [full short comparison](summary.json) from this
directory with

```sh
python3 -B check.py rows/seed.txt.gz
python3 -B check.py rows/seed.txt.gz rows/fixed.txt.gz rows/comoving.txt.gz rows/boost.txt.gz
```

## One full crossing

The fixed grid retained **99.798%** of its starting magnetic energy.
On the comoving grid the ratio was **99.99986%**. The joint boost
changed the endpoint magnetic field by only 2.20 × 10⁻¹⁴ in scaled
L1 units. The fixed-grid departure from a cyclic shift of the
starting field was 0.01417 in those units.

| Mesh at t = 1 | Energy ratio | Axial leakage | Translation error |
| --- | ---: | ---: | ---: |
| Fixed | 0.997976706 | 0.001192761 | 0.01417290 |
| Comoving | 0.999998591 | 0.000017021 | 0.00002495 |
| Joint boost | 0.997976706 | 0.001192761 | 0.01417290 |

![Energy and axial leakage over one crossing compared with the visible N = 16 fixed-grid measurements from Figure 15](crossing/history.png)

The orange lines trace the [authors’ source PDFs](figure-15/README.md)
for N = 16. The diamonds are independent readings of the printed
page. Only the visible segments are drawn. The published curves are
adapted from Springel, Mayer & Pakmor (2026), [Figure 15](https://arxiv.org/pdf/2609.35989v1#page=27),
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

The [comparison with Figure 15](FIGURE15.md) shows a large difference
in the fixed-mesh curves. At t = 1/2 the energy ratio here was 0.9988
and the value read from the paper was about 0.8518. At t = 1 the
paper's energy curve lies outside the plot. The axial leakage here
was 0.00119 against about 0.00611 in the paper. Each curve uses its
own initial energy. The initial curl here already loses 15.05% of
the continuum energy, and no native reference field was available.
This single grid does not establish convergence or paper agreement.

All [registered controls](CROSSING.md) passed on revision `7ea1a9e292`.
After two Rust and six Python checks, the seed matched the original
stream byte for byte. Each of the three 1,024-step REANA runs
reproduced the earlier t = 1/16 measurements exactly. Across 6,144
predictor and corrector stages, density and pressure stayed above
0.9999995 and 0.9999992 respectively. The maximum projection residual
was below 1.001 × 10⁻¹¹. The geometric conservation defect was zero,
as was the change in each summed conserved quantity at all 17 saved
frames per trajectory at the reported precision.

| RMS divergence at t = 1, field per code length | Least-squares trace | Arithmetic faces | Limited faces |
| --- | ---: | ---: | ---: |
| Fixed | 9.092 × 10⁻⁵ | 9.092 × 10⁻⁵ | 1.606 × 10⁻⁴ |
| Comoving | 1.005 × 10⁻⁴ | 1.005 × 10⁻⁴ | 1.954 × 10⁻⁴ |
| Joint boost | 9.092 × 10⁻⁵ | 9.092 × 10⁻⁵ | 1.606 × 10⁻⁴ |

The [receipts](crossing/provenance.json) record the commands, resources
and hashes. From this directory, replay the [full measurements](crossing/summary.json)
and then regenerate the plot with Matplotlib.

```sh
python3 -B check.py --crossing crossing/seed.txt.gz crossing/fixed.txt.gz crossing/comoving.txt.gz crossing/boost.txt.gz | cmp - crossing/summary.json
python3 -B plot_crossing.py
```
