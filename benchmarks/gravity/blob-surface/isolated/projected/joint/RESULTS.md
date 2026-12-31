# A lower opening fraction balances the seam mismatch

31 December 2026 UTC · [Issue 492](../../../../../ISSUE_492.md) · [Registration](PROTOCOL.md)

**The smallest combined opening and closing seam mismatch on the
registered 8³ scan occurs at t = 7/16 = 0.4375, not at the half
reduction t = 1/2.** All 36 histories completed all 32 steps and
passed every registered work, energy, entropy, positivity, momentum,
mass and divergence check. The summed squared mismatch over the four
field/spin cases falls from 6.7885 × 10⁻⁵ at t = 1/2 to
5.5432 × 10⁻⁵ at t = 7/16. The normalized combined ratio falls from
0.27735 to 0.25062. This is an 8³ calibration result; it does not
establish a converged force law or qualify collapse.

The table gives the positive-spin guide-field history. `open` and
`close` are the accumulated squared mismatch sums E_open and E_close
from the [registration](PROTOCOL.md); `total` is their sum. `R`,
`R_open` and `R_close` normalize them by the raw direct-gravity sums
on the same trajectory. The last column is the zero-field partner's
R.

| t | open | close | total | R | R_open | R_close | zero R |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.2500 | 3.5164e−05 | 5.5422e−07 | 3.5719e−05 | 0.40236 | 0.56445 | 0.07090 | 0.40229 |
| 0.3125 | 2.2909e−05 | 2.8881e−07 | 2.3198e−05 | 0.32426 | 0.45560 | 0.05118 | 0.32437 |
| 0.3750 | 1.3273e−05 | 2.6326e−06 | 1.5905e−05 | 0.26850 | 0.34678 | 0.15452 | 0.26888 |
| 0.4375 | 6.2556e−06 | 7.5651e−06 | 1.3821e−05 | 0.25029 | 0.23807 | 0.26194 | 0.25096 |
| 0.5000 | 1.8571e−06 | 1.5061e−05 | 1.6918e−05 | 0.27692 | 0.12972 | 0.36959 | 0.27778 |
| 0.5625 | 7.7452e−08 | 2.5155e−05 | 2.5233e−05 | 0.33818 | 0.02649 | 0.47765 | 0.33911 |
| 0.6250 | 9.1669e−07 | 3.7971e−05 | 3.8888e−05 | 0.41984 | 0.09114 | 0.58684 | 0.42077 |
| 0.6875 | 4.3749e−06 | 5.3499e−05 | 5.7873e−05 | 0.51217 | 0.19910 | 0.69657 | 0.51310 |
| 0.7500 | 1.0452e−05 | 7.1747e−05 | 8.2200e−05 | 0.61039 | 0.30774 | 0.80667 | 0.61132 |

At t = 1/2 the closing error dominates. Lowering the opening fraction
to 7/16 raises the opening error slightly while reducing the closing
error by more than half, lowering their sum. The minimum lies between
the two neighboring registered points 0.375 and 0.5; no continuous
minimization was performed. The opening error is almost zero near
0.5625, but the corresponding closing error makes the sum larger.

Summed over all four spin/field cases, the totals and ratios are:

| t | Σ total | Σ ratio |
| ---: | ---: | ---: |
| 0.2500 | 1.4285e−04 | 0.40232 |
| 0.3125 | 9.2823e−05 | 0.32432 |
| 0.3750 | 6.3711e−05 | 0.26869 |
| 0.4375 | 5.5432e−05 | 0.25062 |
| 0.5000 | 6.7885e−05 | 0.27735 |
| 0.5625 | 1.0121e−04 | 0.33865 |
| 0.6250 | 1.5589e−04 | 0.42030 |
| 0.6875 | 2.3191e−04 | 0.51263 |
| 0.7500 | 3.2930e−04 | 0.61086 |

## Collapse and core measurements

The physics changes only weakly across the scan. Positive spin,
guide field unless noted, at t = 1/8 with the same fixed 8³ grid.
Polar outward flux is zero in every history. The limited shared-face
RMS is the endpoint divergence diagnostic; the cell least-squares and
arithmetic-face values are 3.68 × 10⁻⁴ for the guide field.

| t | Peak / mean guide | Peak / mean zero | Δ core mass | Δ core Lz/M | Δ core B energy | Polar outward | Impulse change | Limited ∇·B RMS |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.2500 | 2.6852 | 2.6863 | +18.375% | +5.896% | +32.554% | 0 | 22.968% | 0.002246 |
| 0.3125 | 2.6852 | 2.6863 | +18.375% | +5.895% | +32.556% | 0 | 22.988% | 0.002245 |
| 0.3750 | 2.6852 | 2.6863 | +18.375% | +5.894% | +32.558% | 0 | 23.006% | 0.002245 |
| 0.4375 | 2.6852 | 2.6864 | +18.376% | +5.893% | +32.560% | 0 | 23.020% | 0.002245 |
| 0.5000 | 2.6852 | 2.6864 | +18.376% | +5.892% | +32.561% | 0 | 23.033% | 0.002244 |
| 0.5625 | 2.6852 | 2.6864 | +18.376% | +5.892% | +32.563% | 0 | 23.047% | 0.002244 |
| 0.6250 | 2.6852 | 2.6864 | +18.376% | +5.891% | +32.565% | 0 | 23.065% | 0.002243 |
| 0.6875 | 2.6852 | 2.6864 | +18.376% | +5.890% | +32.567% | 0 | 23.090% | 0.002242 |
| 0.7500 | 2.6852 | 2.6864 | +18.375% | +5.889% | +32.569% | 0 | 23.121% | 0.002241 |

The peak stays below 3.3 on this 8³ grid for every fraction. The
closing factors range from 0.9602 to 1.2938 across the scan, and no
projection contacted an impulse interval endpoint (zero contacts in
all 1,152 accepted steps). The largest impulse change remains about
23%, so the force still departs substantially from direct gravity.
The 16³ and 32³ grids are not measured by this registration.

## Conservation and controls

Across all 36 histories (1,152 steps), the largest absolute joint gas
plus pair-energy defect from the initial state was 1.178 × 10⁻¹³ and
the largest single-step defect 8.113 × 10⁻¹⁴. The largest signed face
identity error was 1.177 × 10⁻¹³, gas work error 2.856 × 10⁻¹⁶,
local work error 1.426 × 10⁻¹⁶, relative mass error 2.080 × 10⁻¹⁶
and momentum error 1.553 × 10⁻¹⁷. The smallest full-step entropy
increase was +1.250 × 10⁻⁵, the smallest pressure 0.0789086 and
density 0.861648. Accumulated kick heat and entropy changes were
below 2.00 × 10⁻¹⁸ and 2.19 × 10⁻¹⁷. Direct pair and potential checks
stayed below 9.33 × 10⁻¹⁵ and 7.11 × 10⁻¹⁵. The smallest closing
capacity margin was 2.738 × 10⁻⁶ and the largest work residual
6.505 × 10⁻¹⁸. Positive and negative spin totals agree to 5.5 × 10⁻¹⁵
relative or better; the zero-field histories keep zero field and
divergence. The zero-field and guide peak-density difference is
1.16 × 10⁻³ at most.

The [35 Rust controls](rust.json) and [6 reader controls](reader.json)
passed in separate REANA workflows, and the [36 history workflows](runs.json)
each passed the independent [reader](../../stencil/measure.py)
reconstruction of the opening fraction, closing projection, face
ledger, endpoint gravity and all mismatch sums. The [paired
report](paired.json.gz) reproduces the committed residuals and
ranking. The build at `a4e353b1080e93a8e654f400f0004aa543da8a09`
passed format, Clippy and both release builds on the locked Linux
worker. An initial inline workflow template was rejected by the
REANA template layer before any job started; those empty failed
workflows were replaced by the staged `run.sh` workflows recorded
here.

## What remains

The scan identifies 7/16 as a better local candidate than one half
for this fixture, but it does not test a 16³ or 32³ collapse, a
converged cloud reference, higher contrast, entropy-closing at a new
grid, polar outflow, or the paper's barotropic cloud. The existing
[stencil 16³ result](../../stencil/RESULTS.md), the
[opening/cross limits](../stencil/cross/RESULTS.md), the failed 5×
slab, the spin-resolution question and the open G-COLLAPSE sphere
remain unchanged.

## Reproduce

From this directory, after checking out the recorded release and
restoring the native workflow files as needed:

```sh
python3 -B compare_joint.py > report
gzip -dc paired.json.gz | cmp - report
```

The committed compressed rows contain every reader output; the
receipts in `rust.json`, `reader.json` and `runs.json` bind input and
output digests to the recorded workflow names.
