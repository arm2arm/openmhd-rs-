# Cooled radial waves fall short of the linear prediction

**Both gases failed the [registered linear comparison](PROTOCOL.md).**
At 64² the density wave first weakened and then grew above its initial
amplitude, as predicted. Its final amplitude was **7.26% low for γ = 2**
and **9.30% low for γ = 5/3**. Each exceeds the 5% limit. Both errors
over the full trajectory also exceeded 5%. All four laminar controls
passed. The evidence supports a resolution study before any longer
gravitoturbulence run.

## What changed with resolution?

The [driver](../../../crates/mhd-vector-pot/examples/sheet-cooled.rs)
used the contact option, β = 20, ν = 0.001 and thermal conductivity
0.06 in the 8 × 8 sheet. The radial wavelength is 4. Each perturbed
run started at Q₀ = 1.05 and ended at Ωt = 6. D is the signed cosine
coefficient of the density perturbation divided by its seed amplitude.
It starts at one. The error E uses both quadratures of density,
both in-plane velocities and pressure over all 97 samples.

| γ | Cells | E | Outside mode | Time of minimum D | D at 6 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2 | 16² | 89.586% | 2.906% | 6.0000 | −0.17557 |
| 2 | 32² | 29.775% | 2.150% | 2.4375 | 1.76970 |
| 2 | 64² | **5.402%** | 1.346% | 1.8750 | 2.72575 |
| 2 | Linear reference | — | — | 1.7500 | 2.93919 |
| 5/3 | 16² | 102.430% | 4.657% | 6.0000 | −0.62598 |
| 5/3 | 32² | 34.331% | 1.857% | 4.0000 | 0.92008 |
| 5/3 | 64² | **6.047%** | 0.859% | 2.6250 | 1.75635 |
| 5/3 | Linear reference | — | — | 2.4375 | 1.93649 |

The 16² runs ended with the opposite density sign. At 32² the γ = 5/3
wave was recovering but still below its initial amplitude. Both 64²
minima occurred later than the reference minima. The frozen adiabatic
frequency squared first became negative at sampled times 2.50 and 2.25
for γ = 2 and 5/3 respectively. This proxy omits heat transport and
cooling in the perturbations. It does not predict both turnaround times.

E decreased strictly. The measured orders across the three grids were
2.026 and 2.041, above the required 1.5. Both finest-grid outside
fractions passed the 5% limit. At 32², halving Δt changed the normalized
trajectory by 2.52 × 10⁻⁷ and 5.18 × 10⁻⁷ respectively. Halving the
seed changed it by 2.91 × 10⁻⁶ and 4.99 × 10⁻⁶. All four differences
passed the 0.002 limit. These changes are small compared with the
32² errors against the independent continuum solution.

## Where the response departs from the equations

The following is a retrospective diagnostic, separate from the
[registered verdicts](results.json). Integrate two linear identities
along the **measured** trajectories. Use `dc`, `us` and `vs` from the
archived `ROW` records for D, U and V. With k = π/2 and S = 1.5, the
continuum equations predict zero for each signed difference

    r_D = D(6) − D(0) + k ∫ U dt
    r_V = V(6) − V(0) + (2−S) ∫ U dt − ν k ∫ (S D − k V) dt.

Integrals use composite Simpson weights (1, 4, 2, …, 4, 1) times
Δt_sample/3 over [0,6] with Δt_sample = 1/16.

| γ | History | r_D | r_V |
| --- | --- | ---: | ---: |
| 2 | [32²](rows/g2-32-wave.txt) | −0.039185 | +0.044518 |
| 2 | [64²](rows/g2-64-wave.txt) | −0.003124 | +0.007919 |
| 5/3 | [32²](rows/g53-32-wave.txt) | −0.034849 | +0.030392 |
| 5/3 | [64²](rows/g53-64-wave.txt) | −0.004129 | +0.005969 |

Repeating the sums with every other sample changes each entry by less
than 10⁻⁶. These are differences in projected wave evolution, distinct
from the box conservation residual. Both decrease on refinement. The
data point to spatial error, but cannot distinguish the effects of face
reconstruction, gravity, shear sources and explicit transport. The
largest sampled max/min ratios were 1.000056 for density and 1.000093
for pressure, far below the [1.25 blend threshold](../../../crates/mhd-vector-pot/src/shearing.rs).
The saved samples
do not record every intermediate stage. They give no evidence for
attributing this discrepancy to the steep-jump flux.

## The laminar stress check

The two [fixed homogeneous controls](nulls.json) balanced cooling with
viscosity alone. Each produced a mean viscous stress of 0.0015 and a
cooling rate of 0.00225 per unit area over [0,1]. The absolute mean
Reynolds and gravity stresses were each below 10⁻²⁹. Pressure-weighted
α matched the discrete prediction α_eq/F at both γ values.

| γ | Mean Q | Pressure-weighted α | Continuum α_eq |
| --- | ---: | ---: | ---: |
| 2 | 0.477465 | 0.01111111118 | 1/90 |
| 5/3 | 0.355881 | 0.02000000013 | 0.02 |

In the separate cooling nulls Q fell from 1.05 to 0.93586 and 0.92173
over six time units. Both histories matched the homogeneous solution
to the 10⁻¹⁰ absolute limit. Agreement with α_eq in an unperturbed
sheet cannot establish gravitational transport or saturation.

## Verification and next comparison

The [REANA receipts](rows/provenance.json) record the solver build at
`eaa569b08b`, three Rust controls, four Python controls and 14 completed
trajectories. All 1,198 samples and 86 energy windows passed their
individual checks. The largest relative cooling-law error was
7.18 × 10⁻⁷ against 0.001. The largest absolute energy residual
divided by cooling was 6.56 × 10⁻¹¹ against 0.1. The peak conservative
budget error per area was 2.31 × 10⁻¹⁴. Reconstructing the endpoint
projections from the cell integrals agreed within 1.18 × 10⁻¹¹.

From this directory, `python3 -B check.py rows --nulls` reproduces the
[passing null review](nulls.json). The [full review](results.json)
uses `python3 -B check.py rows` and returns status 1. Each case's
`passed` field covers its individual checks. The two failed accuracy
decisions appear under `comparison`.

Next, register a matched 64² repeat and 128² refinement at the same
physical endpoint, keeping the CFL checks and both 5% limits. Project
the accepted stage-by-stage mass and momentum transfers and source
terms onto the same radial mode to locate the error before changing
the operator. The original failures stand. This study releases no
longer run.
