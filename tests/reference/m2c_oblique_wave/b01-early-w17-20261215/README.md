# Cleaning scalar and auxiliary motion in B01 windows 10–17

15 December 2026 UTC · [Early-window protocol](../../../../benchmarks/m2/alfven/cleaning/EARLY.md) · [Decision and hashes](decision.json)

Both fits passed on the six periodic 8³ trajectories through W17,
starting from the W9 endpoints at the registered chart change.
The recorded parent, accepted stream, predictor, endpoint and clock
were checked for each case. This comparison uses ideal MHD in code
units with binary64, γ = 5/3 and unit permeability.

| Quantity | Result |
| --- | ---: |
| Accepted intervals | 12,340 |
| Intervals with different endpoint face keys | 9,150 |
| Cell-stage comparisons per fit | 12,636,160 |
| Largest SVD absolute error | < 5.625e−22 |
| Largest fixed-order absolute error | < 6.618e−23 |
| Exact auxiliary positions and windings at window ends | 48/48 |
| Largest unwrapped displacement discrepancy | < 9.000e−16 |
| Largest share of the displacement allowance | < 0.395% |

All 48 windows detected replacement of the Heun velocity by the
initial velocity alone or by a mass-weighted velocity. The winding
numbers stayed fixed here. A change in the endpoint face keys does
not measure contact duration or identify all intermediate crossings.

## Reproduction

The initial W10 scalar directory is [shared with its first review](../b01-early-w10-20261215/README.md).
The W10 input packets were byte-identical. For each frame the joined
origin series begins with the original W9 and W10 sealed states and
the W10 velocity history. The native checker used the full contiguous
sequence. The portable check reads each scalar packet once, rejects
overlap and gaps and reproduces the same decision. Use Python 3.10+
from the repository root.

```sh
d=benchmarks/m2/alfven/cleaning
p=tests/reference/m2c_oblique_wave
a=$p/b01-early-w17-20261215
python3 -B "$d/test_prefix.py" -v
python3 -B "$d/prefix.py" "$a/scalar" "$a/origins" 17 "$a/decision.json" \
    --previous "$p/b01-early-w10-20261215/scalar"
```

W10 used nnewl2 jobs 3415–3426. W11–17 used 3449–3532,
with four CPUs and 16 GiB for each odd recorder job and one CPU
and 4 GiB for each even auxiliary replay. Job 3806 independently
joined the records using `5f56b15638d2afcf59791a140e54d5d83ad5c5b1`.
The full member-list SHA-256 before sharing W10 packets is
`91c454454f588174e78591624acb24c672854ffa4369241e273bdc1635756311`.

The [original W1 damping control](../b01-start-w1-20261215/README.md)
remains failed. This sequence does not yet reach W36. Full-period
gauge, field transport and accuracy checks remain open.
