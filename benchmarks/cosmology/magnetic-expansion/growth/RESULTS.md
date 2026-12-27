# Coupled growth across a transverse field

**All eight perturbed boxes passed the registered growth, phase,
clock and accounting checks.** On the finer grid the gas approached
the continuum prediction more closely. The dark matter error grew
from about 0.048% to 0.144%. Both are below the 2% bound.

The [23 REANA workflows](rows/provenance.json) on 27 December 2026 UTC
used Linux release `cc6c3eb971` and reader `40457e06ea`. Seven
exact Rust tests and six independent reader controls passed. Both
[homogeneous cases](through-null.json) then reproduced every physical
record of the [earlier run](../joint/RESULTS.md) exactly. Native
checkpoint hashes identify the build. They were checked within each
build. The four [8³ runs](through-8.json) passed before the four
16³ runs were submitted. The [full archive](through-16.json)
includes each harmonic at all 392 perturbed step boundaries.

## What grew

The table gives the final fundamental amplitude divided by the
measured initial amplitude in the 64-step runs. The gas starts
with a cell-averaged sinusoid. The particles begin on a displaced
lattice. Each reference solves the [continuum equations](PROTOCOL.md#independent-linear-prediction)
independently of either spatial discretization.

| Initial field | Grid | Gas | Gas target | Dark matter | Dark matter target |
|---|---:|---:|---:|---:|---:|
| Zero | 8³ | 1.191740 | 1.195827 | 1.249345 | 1.249946 |
| Zero | 16³ | 1.194334 | 1.195827 | 1.248152 | 1.249946 |
| Transverse | 8³ | 1.187058 | 1.191718 | 1.249341 | 1.249944 |
| Transverse | 16³ | 1.190076 | 1.191718 | 1.248149 | 1.249944 |

Across both step sizes the largest growth errors were 0.3910% for
gas and 0.1438% for particles, rounded up. The largest absolute phase
shift was below 6.97 × 10⁻¹⁰ radians. Doubling the number of steps
changed any final fundamental by at most 1.435 × 10⁻⁶ in relative
terms. The largest ratio to the allowed CFL step was 0.958 or less.

The field slowed the gas growth. At 64 steps the measured reduction
was 0.004682 on 8³ and 0.004258 on 16³, against a predicted 0.004109.
The differences between the paired dark matter growth factors were
−3.334 × 10⁻⁶ and −2.641 × 10⁻⁶, against −2.504 × 10⁻⁶.
The improvement in that difference coexists with the larger error
in the individual dark matter growth factors.

## Field response and energy

The field is initially uniform, so the linear prediction for its
response is Dg − 1. The table gives the signed cosine of the change
in the comoving transverse field divided by B₀ times the measured
initial gas mode. The last column subtracts the measured gas
compression from this response. These are diagnostics.

| Grid | Steps | Field response | Linear target | Response minus gas compression |
|---:|---:|---:|---:|---:|
| 8³ | 32 | 0.187588 | 0.191718 | +0.00052838 |
| 8³ | 64 | 0.187587 | 0.191718 | +0.00052838 |
| 16³ | 32 | 0.190215 | 0.191718 | +0.00013723 |
| 16³ | 64 | 0.190213 | 0.191718 | +0.00013722 |

The maximum h |div B*| / (√a √ρg/4) was below 1.19 × 10⁻¹⁶
for the least-squares trace, 3.77 × 10⁻¹⁶ for arithmetic face
fluxes and 4.99 × 10⁻¹⁶ for limited face fluxes. The perturbation
varies perpendicular to the field. This symmetry is a weak test of
divergence on general meshes. Relative species mass errors stayed
below 9.05 × 10⁻¹⁴. All 200 perturbed restart pairs agreed exactly.

In the 64-step guide runs the cumulative raw energy defect
Δ(E* + Tdm + aU) − Σ (U_old + U_new)Δa/2 − Σ ΔW_B was
−1.669 × 10⁻¹² on 8³ and −4.770 × 10⁻¹³ on 16³.
Gas kick work minus the measured face transport work changed
sign from −1.329 × 10⁻¹² to +7.443 × 10⁻¹⁴. The raw defect
persists when the clock is refined. The source and kick checks
measure whether the recorded energy changes can be accounted for.
They do not require the raw defect to vanish. No repair was applied.

Run these commands here to reproduce each decision from the final
inventory.

~~~sh
python3 -B growth.py rows --through null
python3 -B growth.py rows --through 8
python3 -B growth.py rows --through 16
~~~

The experiment uses fixed cells, a weak compression and a short
expansion from a = 0.25 to 0.3125. The [strip refinement failure](../RESULTS.md),
changing gas geometry, nonlinear collapse and the matched AREPO box
remain separate.
