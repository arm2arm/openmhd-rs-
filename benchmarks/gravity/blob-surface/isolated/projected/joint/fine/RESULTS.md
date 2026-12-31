# 16³ confirms the 7/16 ordering

31 December 2026 UTC · [Issue 492](../../../../../ISSUE_492.md) · [Registration](PROTOCOL.md) · [8³ scan](../RESULTS.md)

**The 16³ histories preserve the 8³ ordering: t = 7/16 has the smaller
combined opening and closing seam mismatch than t = 1/2.** All eight
histories completed all 32 steps and passed every registered energy,
entropy, positivity, momentum, mass, work, divergence and reader
check. Summed over the four spin/field cases, the total mismatch is
7.9098 × 10⁻⁵ at t = 7/16 versus 1.0491 × 10⁻⁴ at t = 1/2, and
the normalized ratio is 0.44844 versus 0.51644. Both fractions reach
3.4246 times the mean density in the guide-field run and 3.4255 in
the zero-field run, first crossing 3.3 on step 30. No run has polar
outflow.

## Mismatch at 16³

Positive spin, guide field unless noted. `open` and `close` are the
accumulated E_open and E_close sums from the [protocol](PROTOCOL.md);
`total` is their sum. `R`, `R_open` and `R_close` use the raw direct
sums on the same trajectory. The zero-field partner's totals differ
by less than 1.1% and preserve the same ordering.

| t | open | close | total | R | R_open | R_close | zero total | zero R |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.4375 | 1.4240e−06 | 1.8248e−05 | 1.9672e−05 | 0.44727 | 0.17002 | 0.60985 | 1.9876e−05 | 0.44962 |
| 0.5000 | 1.3280e−07 | 2.5971e−05 | 2.6105e−05 | 0.51522 | 0.05192 | 0.72755 | 2.6348e−05 | 0.51766 |

Summed over guide/zero and plus/minus spin:

| t | Σ open | Σ close | Σ total | Σ ratio |
| ---: | ---: | ---: | ---: | ---: |
| 0.4375 | 5.697e−06 | 7.340e−05 | 7.9098e−05 | 0.44844 |
| 0.5000 | 5.313e−07 | 1.0437e−04 | 1.0491e−04 | 0.51644 |

Lowering the opening fraction raises the opening mismatch and lowers
the closing mismatch by more, in the same direction as the 8³ scan.
The two grids give different absolute normalized values (8³ was
0.25062 vs 0.27735), so the magnitude is not converged. The ordering
is preserved. Positive and negative spin totals agree to 6.9 × 10⁻¹⁵
relative or better.

## Core and thermodynamic measurements

Positive spin, guide field unless noted, at t = 1/8. Peak is maximum
cell density divided by the instantaneous box mean; core changes use
the fixed central cube. Polar outward flux is zero in every history.
The limited shared-face divergence is the endpoint RMS; the cell
least-squares and arithmetic-face values are 9.444 × 10⁻⁴ for the
guide field.

| t | Field | Peak / mean | Δ core mass | Δ core Lz/M | Δ core B energy | Polar outward | Impulse change | Limited ∇·B RMS |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.4375 | Guide | 3.4246 | +20.943% | +9.490% | +34.237% | 0 | 9.215% | 0.001521 |
| 0.5000 | Guide | 3.4246 | +20.943% | +9.490% | +34.236% | 0 | 9.226% | 0.001523 |
| 0.4375 | Zero | 3.4255 | +20.958% | +9.728% | — | 0 | 9.189% | 0 |
| 0.5000 | Zero | 3.4255 | +20.958% | +9.728% | — | 0 | 9.199% | 0 |

The core quantities differ only in the fifth decimal place or below
between the two fractions, although the closing factor ranges differ:
with the guide field the ranges are [1.0119, 1.2386] at 7/16 and
[1.0140, 1.2898] at 1/2. No projection contacted an interval endpoint
(zero contacts in all 256 steps). The peak guide-minus-zero difference
is 8.68 × 10⁻⁴; the guide and zero-field magnetic-energy diagnostics
vanish identically in the zero-field partners.

Across the eight histories, the largest absolute joint gas plus pair
energy defect was 5.526 × 10⁻¹² and the largest single-step defect
5.456 × 10⁻¹². Gas work error was at most 2.081 × 10⁻¹⁶, local work
error 1.750 × 10⁻¹⁶, relative mass error 2.081 × 10⁻¹⁶ and momentum
error 8.61 × 10⁻¹⁸. The smallest pressure was 0.0590026, density
0.722398 and full-step entropy increase +1.917 × 10⁻⁶. Kick heat and
entropy stayed below 2.22 × 10⁻¹⁹ and 2.39 × 10⁻¹⁸. Direct force
probes stayed below 1.91 × 10⁻¹⁴ in acceleration and 2.38 × 10⁻¹⁴
in potential; the smallest closing capacity margin was 3.760 × 10⁻⁶
and the largest work residual 1.344 × 10⁻¹⁷.

## Provenance and limits

The [8 history workflows](runs.json) reused the verified Linux binary
at source `a4e353b1080e93a8e654f400f0004aa543da8a09` (SHA-256
`0894fae6...b238a`) and the six reader controls from the coarse study.
The [paired report](paired.json.gz) replays both the parent 8³ report
and these 16³ checks; every input digest, receipt, header fraction,
face transfer, endpoint potential and mismatch sum matches.
No production default changed.

This confirms a local seam-mismatch ordering at two resolutions. It
does not provide a converged cloud reference, a 32³ result, higher
contrast, non-periodic outflow, or the published barotropic cloud.
The force correction still changes about 9.2% of the raw impulse at
16³, though the recorded core diagnostics are nearly insensitive to
the opening fraction. The 32³ CFL-amended clock and the remaining
issue #492 items are not qualified by this registration.

## Reproduce

From this directory:

```sh
python3 -B compare_fine.py > report
gzip -dc paired.json.gz | cmp - report
```
