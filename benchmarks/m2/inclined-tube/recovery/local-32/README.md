# Local reaches the energy stroke at N = 32 and misses the axial stroke

At t = 1/16, **Local reduced both Figure 15 discrepancies relative
to Drift and Jump** on the 32 × 32 × 64 mesh. Its magnetic energy
was only 0.00718 percentage points above the printed estimate.
Its axial component fell below the printed stroke. Local's mean
vector error against the translated seed remained 3.78 times Drift's.

![Drift, Jump and Local at N = 16 and N = 32, comparing both Figure 15 readings and the independent translation error](local.png)

## Two grids, different outcomes

Local [infers a tangential direction](../README.md#what-changed-on-each-face)
from the evolving magnetic field in 14 samples near each face.
It uses no prescribed tube axis in the flux update. The new
[paired run](PROTOCOL.md) keeps the rule fixed, takes 128 Heun
steps of 1/2048 and uses the same Drift material history for all
256 stages. It reproduces the [archived N = 32 Drift](../../magnetic-traces/short-32.json)
hashes and diagnostic frames exactly. Jump uses the earlier
measurements from that archive.

Energy is the percentage of initial magnetic energy retained.
Axial is 1000 times the mean absolute component along (−1,0,2)/√5
divided by initial RMS field. Gaps are absolute differences from
the printed estimates. Translation is the mean vector error against
the translated discrete seed divided by field scale 0.001.

| N = 32 | Energy (%) | Gap (points) | Axial × 1000 | Gap × 1000 | Translation |
| --- | ---: | ---: | ---: | ---: | ---: |
| Figure 15 | 98.391597 | — | 1.116968 | — | — |
| Drift | 99.985975 | 1.594378 | 0.517633 | 0.599335 | 0.004097 |
| Jump | 98.362247 | 0.029350 | 1.926509 | 0.809541 | 0.015814 |
| Local | 98.398773 | 0.007176 | 0.695252 | 0.421716 | 0.015469 |

The [printed estimates](../../figure-15/README.md) are adapted from
Springel, Mayer & Pakmor (2026), [Figure 15](https://arxiv.org/abs/2609.35989v1)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The printed strokes span 98.3231–98.4622% and 1.07366–1.14802
in scaled axial units. Both Jump and Local fall within the energy
stroke and their ordering is finer than the reading precision.
All three miss the axial stroke.

At [N = 16](../README.md), Local reached the axial stroke and Jump
was closer in energy. On refinement the printed axial reading rose
from 0.951723 to 1.116968 while Local fell from 0.921151 to 0.695252.
Local had the smallest absolute axial gap on both meshes, yet
the gap grew from 0.030572 to 0.421716.

| Translation comparison | Local − Drift | Local / Drift | Local − Jump | Local / Jump |
| --- | ---: | ---: | ---: | ---: |
| N = 16 | +0.011460 | 3.21633 | −0.000551 | 0.96793 |
| N = 32 | +0.011372 | 3.77562 | −0.000345 | 0.97815 |

## What changed during curl recovery?

For Local the accepted induction targets contributed +0.132639 in
scaled axial units and recovery contributed +0.562613. Both were
smaller than the N = 16 contributions of +0.202541 and +0.718610.
The [same projection check](../PROTOCOL.md#freeze-each-accepted-target)
on each frozen target assigns +0.000015 to removing eight null modes,
+0.562766 to removing the component along the discrete derivative
symbol and −0.000169 to the two-pass result relative to the closest
representable curl. These are accumulated signed changes in a
nonlinear observable. In energy, the targets lost 1.601010 percentage
points and recovery lost 0.000218 more.

At N = 32 the endpoint RMS divergences in 10⁻⁵ field per code
length depend on the independent estimator. Local had smaller
linear least-squares trace and arithmetic-face errors than Jump
and a larger limited-face error.

| Treatment | Linear trace | Arithmetic faces | Limited faces |
| --- | ---: | ---: | ---: |
| Drift | 13.6058 | 13.6058 | 22.7619 |
| Jump | 9.5821 | 9.5821 | 15.9928 |
| Local | 9.5702 | 9.5702 | 16.0795 |

Across all 128 steps, independent Fourier predictions matched
the recovered fields within 7.44 × 10⁻¹⁵ of scale, and independent
two-pass solves within 8.02 × 10⁻¹⁵. The frozen residual stayed
below 2.57 × 10⁻¹⁴. Both cumulative budgets closed within
1.37 × 10⁻¹⁴. Recovered cell pressures agreed within 4.45 × 10⁻¹⁶.
Independently assembled targets agreed within 2.24 × 10⁻¹⁶ of
scale. Drift density and pressure stayed positive and its saved
conserved totals matched the initial totals.

## Scope and evidence

This short fixed-grid comparison uses a prescribed gas history
and one orientation. No grid matched both strokes. Two resolutions
at one time cannot establish convergence. The [matched intermediate
histories](../phase/README.md) show that the reversed axial ordering
persists at the last 23 shared times even under the full measured
range of within-cell deviations. Production defaults and numerical
limits are unchanged.

The [report](report.json), [workflow records](runs.json) and
[replay guide](REPLAY.md) cover seven Rust and five reader controls,
the 1110.80-second trajectory and an independent reduction on REANA.
A [separate regression](READER.md) reproduced the earlier N = 16
report byte for byte with the updated reader. The [dispatch
record](dispatch.json) retains the original in-flight check. The
trajectory requested four CPUs, four Rayon threads and 16 GiB.
The receipt recorded one processor from `nproc`. No speedup is
inferred from the elapsed time.
