# Low-dissipation point transport

Independent replays of the two completed blended crossings separated retained Fourier amplitudes, phases and the residual potential. Each replay used the original accepted geometry and the native shared-face curl. The two replacements below each preserve the other part of the measured potential and its fitted residual. [Original crossing data](BLENDED_UPWIND_POINT.md#first-deforming-comparison)

| Mean-face divergence RMS | 8³ | 16³ |
| --- | ---: | ---: |
| Evolved potential | 2.15928 | 2.19638 |
| Exact amplitudes with measured phases | 2.27528 | 2.21256 |
| Exact phases with measured amplitudes | 2.16126 | 2.19741 |
| Exact translated potential | 2.27288 | 2.21387 |

At 8³ the six measured gains were 0.933–0.964, compared with 0.990–0.995 at 16³. The amplitude replacement recovered the declining mean-face sequence. This motivates reducing the smooth stencil's upwind dissipation. [Native replays and cellwise diagnostics](../../../tests/reference/m2c_one_box_transport/blended-upwind-point-v1/deforming-mode-sensitivity.json) · [Raw archive](../../../tests/reference/m2c_one_box_transport/blended-upwind-point-v1/deforming-mode-sensitivity.tar.gz)

## Face sample and uniform bound

Use the same two corrected compact point samples $p_u,p_d$ with a downstream weight of $31/64$ on unrestricted data:

$$
p_f=p_u+\frac{31}{64}\min(\theta_u,\theta_d)(p_d-p_u).
$$

This yields a smooth upwind dissipation fraction $\sigma=1/32$, one quarter of the earlier $1/8$ blend. The uniform-grid cubic derivative terms and the geometric timestep limit remain the same. An active limiter increases the upwind contribution. [Underlying stencil](COMPACT_UPWIND_POINT.md#point-derivative-at-a-shared-face)

For uniform unrestricted data, use the symbols $R_j,I_j$ and summed Courant number $C$ from the [earlier Heun bound](BLENDED_UPWIND_POINT.md#uniform-grid-stability). With $x=\sigma\sum_j C_j R_j$ and $y$ the signed imaginary argument, $C\le 0.15$ gives

$$
x\le 0.00625,\qquad y^4\le (13C^3/\sigma)x\le 1.404x.
$$

The real nonpositive part of the Heun argument is $-x$. In the squared amplification, $2x^2\le 0.0125x$ and $(x^2+y^2)^2/4\le x^4/2+y^4/2\le 0.702001x$. These two positive terms stay below $2x$. This proves the unrestricted uniform bound at the existing timestep limit. The deformation and active limiter require numerical validation.

## Registered checks

Select `"transport": "low-dissipation-point-v1"` in the F01 driver. Use separate native controls for quadratic consistency on unequal cells, the analytic quartic decay term for both velocity directions, and boost covariance with rigid gauge transport. The Python schema control and the existing F01 numerical regressions apply to this source generation.

After the build and controls, compare the 8³ and 16³ frozen modal rates with the earlier blend on the exact seed-2026112701 fixed meshes. Expect mean decay to decrease at both resolutions. Run the four 8³–16³ fixed and deforming zero-background crossings for that seed after those rate checks. The deforming paths use the verified single-tessellation geometry. Compare the endpoints on REANA with the original stencil, including initial, geometry and timestep hashes. Each divergence RMS must decrease on the first refinement before releasing a 32³ crossing for that family. The full F01 criteria use the registered field, harmonic and divergence checks.

## Measured native controls and frozen rates

REANA verified formatting, strict Clippy, release compilation and test discovery at source `1ac1e48`. The 47 independent Rust controls and 10 Python controls passed. The quartic fixture recovered the registered one-thirty-second damping term in both flow directions. [Verified control catalogue](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/verified-controls.json) · [Build and individual test receipts](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/verified-controls.tar.gz)

The two frozen probes used the archived native initial-input hashes. At all eight sampled phases the earlier blend reproduced its prior raw tendency bytes. Mean decay averaged over phases and modes is in inverse simulation time.

| Jittered mesh | Earlier blend | Low-dissipation profile | Decay reduction |
| --- | ---: | ---: | ---: |
| 8³ | 0.0455202 | 0.0117380 | 74.21% |
| 16³ | 0.0064176 | 0.0016330 | 74.55% |

The reduced decay confirms the intended effect of the new spatial stencil. The two fixed and two deforming crossings measure whether the actual evolved fields meet the first-refinement tests. [Frozen-rate results](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/frozen-rates.json) · [Arrays and workflow receipts](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/frozen-rates.tar.gz)
