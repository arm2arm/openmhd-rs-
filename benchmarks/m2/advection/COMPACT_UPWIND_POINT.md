# Compact upwind point-transport pilot

The F01 endpoint audit fitted the six analytic potential modes with the actual cell-volume weights. At 8³ on the fixed jittered grid, the original transport retained 14–37% of their amplitudes. The compact slope retained 47–71%. Both kept more than 99.9% of their squared potential error inside the fitted analytic modes and constant offset. The fixed run and completed deforming run showed similar attenuation. The rigid comoving run preserved all six modes within $10^{-13}$ at every resolution. [Fourier audit and pinned source outputs](../../../tests/reference/m2c_one_box_transport/bc35d81047/fourier-modes.json)

| Transport and mesh | Resolution | Minimum and maximum amplitude ratios | Largest absolute phase error (rad) |
| --- | ---: | ---: | ---: |
| Original, fixed | 8³ | 0.14264–0.37194 | 0.30572 |
| Compact slope, fixed | 8³ | 0.47031–0.70667 | 0.30444 |
| Quadratic face, fixed | 8³ | 0.18460–0.40958 | 0.76071 |
| Original, fixed | 16³ | 0.71985–0.85447 | 0.07700 |
| Compact slope, fixed | 16³ | 0.89301–0.95402 | 0.13466 |
| Quadratic face, fixed | 16³ | 0.76305–0.87054 | 0.12090 |
| Original, deforming | 8³ | 0.14457–0.37317 | 0.30867 |
| Original, deforming | 32³ | 0.95479–0.98028 | 0.03405 |

The diagnostic uses the identity $a_k=\frac12[\cos(2\pi(x_j-x_l))-\cos(2\pi(x_j+x_l))]$ in the translated chart. Each component fits a constant and both sine and cosine columns for those two waves. The complex fitted coefficient divided by its analytic coefficient gives the amplitude ratio and phase. Weighted least squares makes the residual orthogonal to the fitted span. The squared error splits into the error of the fitted modes and offset plus the squared residual. This describes the potential error. The curl and independent divergence diagnostics still act on the evolved cell data. [Reducer](reduce_fourier_modes.py)

An independent solve of the weighted normal equations on all 13 archived outputs reproduced the amplitude and phase of all 78 modes within $1.0\times10^{-14}$. The largest condition number of the weighted Gram matrices was 2.006.

## Point derivative at a shared face

For each potential component let $g_j$ be the existing compact curvature-corrected slope and $q_j(d)=d^T H_j d/2$ the quadratic term from the existing wide fit. Choose the S6 upwind donor $j$ for receiver $i$. Let $p$ be the other owner in the donor's face image, $d_j=x_f-c_j$ the donor-to-face offset and $r=c_p-c_j$ the centroid chord. Use the increment

$$
s_{jf}
 = g_j\cdot d_j + q_j(d_j) - \tfrac14 q_j(r)
   + \tfrac16(a_p-a_j-g_j\cdot r).
$$

Apply the smooth-extrema scale $\theta_j$ to the full increment, including the chord jump. The receiver's linear fit uses

$$
(a_j-a_i)+\theta_j s_{jf}
 - \theta_i\bigl(q_i(d_i)-\tfrac1{12}q_i(r)\bigr),
\qquad d_i=x_f-c_i.
$$

The chord sign has no effect on $q_i(r)$. For an exact quadratic with inactive limiting, $a_p-a_j-g_j\cdot r=q_j(r)$. The donor value is then the exact face value reduced by $q_j(r)/12$. The receiver subtraction cancels both curvature terms and leaves $g_i\cdot d_i$. This gives quadratic consistency on skew faces with a well-conditioned fit.

On a uniform line with spacing $h$ and positive physical advection velocity, $d_j=r/2$. The two Taylor curvature terms cancel. The compact gradient is the central difference, so the right face uses the node-derivative pseudo-flux $(-a_{i-1}+5a_i+2a_{i+1})/6$. The receiver curvature is even across the two faces. Subtracting the left face and dividing by $h$ gives the point derivative with weights $(1/6,-1,1/2,1/3)/h$ on nodes $i-2,i-1,i,i+1$. The first three nonconstant Taylor moments reproduce the first derivative through cubic data. Negative advection reflects the stencil. This is the one-dimensional point-difference formula studied in the convection scheme comparison. The skew-face extension, limiter and time integration require their own measurements. [NASA convection scheme analysis, Eq. 20 and Appendix](https://ntrs.nasa.gov/api/citations/19940017115/downloads/19940017115.pdf)

For a Fourier mode with phase increment $\xi$, the unlimited uniform-grid derivative has symbol $[(1-\cos\xi)^2+i(4-\cos\xi)\sin\xi]/(3h)$. The real part gives nonnegative spatial dissipation in the rate $-vD$ for $v>0$. Its leading term is $\xi^4/(12h)$.

## Registered pilot

The driver selects `"transport": "compact-upwind-point-v1"`. Both Heun stages use the fitted-face timestep limit, the current centroid velocities and the existing shared-face magnetic curl. The rigid comoving path retains its exact constant gauge increment. The native controls check cubic reproduction in both directions on a uniform product mesh, quadratic reproduction on unequal cells, a joint boost and a rigid translation.

After the immutable build and direct controls pass, compare the 8³ and 16³ fixed runs with seed 2026112701 and zero imposed field against their original crossings. Use two CPU threads and 8 GiB per run. Both crossings must reach $t=1$ and pass their own checks. The field error, Fourier amplitudes and phases and the three dimensional divergence RMS values are recorded. Proceed to 32³ on this fixed family only after all three RMS measures fall on the first refinement. Qualification on the full F01 matrix follows the original field, mean and divergence gates. [F01 gates](EVOLUTION.md#geometries-and-measurements)

The REANA build of revision `d244c25` passed formatting, strict workspace Clippy, release compilation and discovery. All 41 individual Rust controls and eight Python controls passed. The cubic, unequal-cell quadratic and boost tests exercised the new native profile directly. The archive records original build-log hashes and masks private REANA user paths in the published copies. [Build and 49 controls](../../../tests/reference/m2c_one_box_transport/compact-upwind-point-v1/verified-controls.json) · [Logs and executable](../../../tests/reference/m2c_one_box_transport/compact-upwind-point-v1/verified-controls.tar.gz)

## Measured fixed pair

Both crossings reached time 1. The independent reviewers matched the geometry, timestep journals and analytic endpoint arrays against the original runs. The recompiled default reproduced the original 8³ native output and observations byte for byte. [Measurements and workflow identities](../../../tests/reference/m2c_one_box_transport/compact-upwind-point-v1/fixed-comparisons.json) · [Fields and raw receipts](../../../tests/reference/m2c_one_box_transport/compact-upwind-point-v1/fixed-comparisons.tar.gz)

| Measurement | Original 8³ | Original 16³ | Compact upwind point 8³ | Compact upwind point 16³ |
| --- | ---: | ---: | ---: | ---: |
| Relative magnetic-field L1 error | 0.80508 | 0.23352 | 0.43183 | 0.06760 |
| Centroid potential L1 error | 0.59755 | 0.17099 | 0.25043 | 0.04045 |
| Cell least-squares divergence RMS | 0.55883 | 1.17796 | 1.54756 | 1.41846 |
| Limited-face divergence RMS | 1.14565 | 1.71942 | 3.46635 | 2.12575 |
| Mean-face divergence RMS | 0.70248 | 1.73547 | 1.92110 | 2.08926 |

The candidate retained 61–79% of the analytic potential amplitudes at 8³ and 93–97% at 16³. The largest absolute phase error fell from 0.1944 to 0.0141 radians. The mean-face divergence rose by 8.75% at the first refinement, missing the 32³ release condition.

![Complex amplitude ratios for the six potential modes on the two fixed jittered grids](../../../docs/images/m2c_moving/transport-fourier-response.png)

Each marker is a fitted mode divided by its analytic coefficient. Radius measures retained amplitude and angle measures phase error. The cross at $(1,0)$ is the analytic reference. [Plot source](plot_fourier_modes.py)

## Mean-face divergence replay

Two REANA replays applied the same native curl to the fitted potential and its residual on each saved mesh. Applying the curl to the full potential reproduced the native magnetic field byte for byte. The independent arithmetic-face sum reproduced the native divergence within $1.19\times10^{-13}$ per cell. [Replay decisions](../../../tests/reference/m2c_one_box_transport/compact-upwind-point-v1/mean-face-split.json) · [Cell arrays and receipts](../../../tests/reference/m2c_one_box_transport/compact-upwind-point-v1/mean-face-split.tar.gz)

| Input to the mean-face diagnostic | RMS at 8³ | RMS at 16³ |
| --- | ---: | ---: |
| Full evolved field | 1.92110 | 2.08926 |
| Curl of the fitted modes and constant | 1.92081 | 2.08972 |
| Curl of the potential residual | 0.03442 | 0.02379 |
| Curl of the exact translated potential | 2.74219 | 2.19931 |
| Analytic magnetic cell averages | 2.36056 | 1.80115 |

The increase is already present in the fitted modes. The two exact-input measurements both decrease, including the one with the same discrete curl and arithmetic-face sum as the evolved field. The coarse crossing retains a substantially smaller fraction of the analytic modes than the finer crossing. Both amplitude and phase enter that comparison. [Replay source](mean_face_split.py)
