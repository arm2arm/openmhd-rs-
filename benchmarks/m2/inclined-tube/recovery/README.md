# Curl recovery adds most of the axial field in Local and Global

**Two treatments that infer direction from the field reduced both
Figure 15 discrepancies at N = 16.** Both entered the printed axial
stroke and retained about 0.677 percentage points more magnetic energy
than the paper estimate. Their mean vector errors against the
translated seed were 3.2 times Drift's. This tradeoff rules out
claiming a more accurate transport method from the two readings alone.

![Magnetic energy and axial ratios at t = 1/16, with the signed axial changes from projection and screening on separate scales](recovery.png)

## Endpoints at t = 1/16

Energy is the percentage retained. Axial is 1000 times the mean
absolute component along (−1,0,2)/√5 divided by the initial RMS
field. Gaps are absolute differences from the printed estimate in
each column's units. Translation is the mean vector error against
the translated discrete seed divided by field scale 0.001.

| Treatment | Energy (%) | Gap (points) | Axial × 1000 | Gap × 1000 | Translation |
| --- | ---: | ---: | ---: | ---: | ---: |
| Figure 15 | 96.745299 | — | 0.951723 | — | — |
| Drift | 99.978295 | 3.232996 | 0.510385 | 0.441338 | 0.005171 |
| Jump | 97.357018 | 0.611719 | 2.952325 | 2.000602 | 0.017182 |
| Transverse | 97.422324 | 0.677025 | 0.940821 | 0.010902 | 0.016638 |
| Projected | 99.887441 | 3.142142 | 3.095230 | 2.143507 | 0.005457 |
| Local | 97.422345 | 0.677046 | 0.921151 | 0.030572 | 0.016631 |
| Global | 97.422329 | 0.677030 | 0.940803 | 0.010920 | 0.016638 |

The [printed readings](../figure-15/README.md) are adapted from
Springel, Mayer & Pakmor (2026), [Figure 15](https://arxiv.org/abs/2609.35989v1)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The strokes span 96.6108–96.8833% in energy and 0.87149–1.01314
in scaled axial units. They measure reading precision. No energy
result fell inside. Only Transverse, Local and Global reached the
axial interval.

## What changed on each face

The [earlier controls](../magnetic-traces/axis/README.md) keep the
mean of the left and right magnetic traces. Jump replaces their
difference with the Compact jump. Transverse keeps only the change
perpendicular to the known tube axis. Projected keeps the change
along that axis projected onto the face. The Riemann fan imposes
the same normal field on both sides.

Local and Global infer directions from the magnetic field at each
stage. For each pair of samples, the cross product gives a normal to
their field plane. Crossing that normal with the face normal gives a
direction shared by the plane and the face. The [field rule](../../../../crates/mhd-vector-pot/src/moving3/stage/tube/moments.rs)
uses a second moment to combine these directions with weights
proportional to their squared lengths. A degenerate moment leaves the
line jump unchanged. Local uses 14 samples, the two incident cells
and six face neighbours of each, keeping repeats. Global uses the
entire box. Neither rule sees the prescribed axis during evolution.

All pairs use the same Drift gas history, full HLLD weight, no
speed shift and a stationary periodic 16 × 16 × 32 mesh. The paired
field advances its own potential and scalar. The [protocol](PROTOCOL.md)
specifies the initial condition, units, Heun steps and fixed limits.

## Where the axial field enters

For each of 64 accepted steps in each replay, freeze its own
finite-volume induction target T and raw curl R. Use the same T and
R to compare the accepted field F with a two-pass solve on T − R
and an independent [Fourier calculation](../../../../crates/mhd-vector-pot/src/moving3/frozen_tube/faces/recovery.rs).
The latter uses three impulse responses of the actual discrete curl.
Removing its eight null modes gives N. Removing the longitudinal
component along the discrete derivative symbol at the other modes
gives the closest representable field P. This direction depends on
the Fourier mode and differs from the tube axis.

The table sums signed changes of the scaled axial observable over
steps. The face column goes from the prior accepted field to T.
The two projection steps together give the change imposed by
the curl constraint. The last column gives the remaining difference
after two screened passes. Rows sum to endpoints up to rounding.

| Treatment | Face | N − T | P − N | F − P |
| --- | ---: | ---: | ---: | ---: |
| Jump | +2.630574 | ≈ 0 | +0.321901 | −0.000150 |
| Transverse | +0.224505 | ≈ 0 | +0.717271 | −0.000955 |
| Projected | +3.236996 | ≈ 0 | −0.141450 | −0.000316 |
| Local | +0.202541 | −0.000050 | +0.719520 | −0.000861 |
| Global | +0.224493 | ≈ 0 | +0.717266 | −0.000955 |

For Transverse, the first pass ended 0.023619 below P in cumulative
axial units. The second returned 0.022664. Most of the +0.716316
recovery came from requiring a curl. Jump and Projected already
acquired a large axial component at their faces. These are signed
differences of a nonlinear observable along the measured trajectories.
The diagnostic fields never fed back into a subsequent step.

Energy changed mostly at the faces. For Local the targets accounted
for −2.577281 percentage points and recovery for −0.000374. The
corresponding Global changes were −2.577297 and −0.000374. The
[N = 32 follow-up](local-32/README.md) reached the printed energy
stroke and missed the axial stroke. Its translation error was
3.78 times Drift’s. Both experiments cover one orientation and
prescribed gas histories. Production methods and limits are unchanged.

## Independent checks

The endpoint RMS divergences below use the trace of the linear
least-squares gradient, arithmetic face fluxes and limited face
fluxes, respectively, in 10⁻⁵ field per code length.

| Treatment | Linear trace | Arithmetic | Limited |
| --- | ---: | ---: | ---: |
| Drift | 9.9445 | 9.9445 | 17.5761 |
| Jump | 8.1936 | 8.1936 | 15.9102 |
| Transverse | 8.1881 | 8.1881 | 15.7395 |
| Projected | 9.9489 | 9.9489 | 17.3875 |
| Local | 8.1884 | 8.1884 | 15.7394 |
| Global | 8.1881 | 8.1881 | 15.7395 |

All three repeated controls reproduced the archived compressed
field pairs, stages and fluxes byte for byte. Drift matched its
archived history in all five pairs. Across all 320 frozen targets the
maximum error against F stayed below 2.62 × 10⁻¹⁵ of field scale
for the Fourier calculation and 2.81 × 10⁻¹⁵ for the direct
re-solve. Its residual stayed below 1.84 × 10⁻¹⁴. Both cumulative
budgets closed within 3.78 × 10⁻¹⁵. Across the replays the cell
pressure mismatch stayed below 4.45 × 10⁻¹⁶ and the independently
reconstructed induction targets agreed within 2.24 × 10⁻¹⁶ of
scale. The Drift density and pressure stayed positive and its
saved conserved totals matched the initial totals.

The [report](report.json) records the errors, field digests and
budgets. The [manifest](runs.json) identifies seven Rust controls,
three reader controls, five replays and one reduction verified on
REANA. The first three reader tests failed to import due to a test
fixture syntax error. Their [receipts](initial-controls.json) and
the [replay guide](REPLAY.md) document the correction.
