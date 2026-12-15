# Cleaning and auxiliary-grid motion at the chart transition

15 December 2026 UTC. These six trajectories use the original W10
inputs, immediately after the registered W9 restart. The 8³ ideal-MHD
oblique waves use the periodic unit cube, γ = 5/3 and binary64 code
units. The three boosts per wave are (0, 0, 0), (2, −1, 0.5) and
(10, 7, −3). See the [early history registration](../../../benchmarks/m2/alfven/cleaning/EARLY.md)
and [cleaning method](../../../benchmarks/m2/alfven/cleaning/PLAN.md).

| Check | Result |
| --- | ---: |
| Accepted intervals | 1,544 |
| Intervals with face-set changes | 1,146 |
| Cell-stage comparisons per fit | 1,581,056 |
| Largest SVD absolute error | 5.030 × 10⁻²² |
| Largest fixed-order absolute error | 5.956 × 10⁻²³ |
| Exact terminal positions and signed windings | 6 of 6 |
| Largest lifted displacement discrepancy | 5.227 × 10⁻¹⁶ |
| Largest fraction of displacement allowance used | 0.229% |

All six histories distinguished omission of the predictor velocity
and substitution of a mass-weighted velocity. There were no winding
changes in this window. A change in the set of faces refers to
the accepted endpoints. This count cannot resolve contacts inside
a step.

The input review ran in jobs 3414 and 3442. Recorder and two-fit
jobs 3415–3425 (odd) used four CPUs and 16 GiB each. S9 reviews
3416–3426 (even) used one CPU and 4 GiB each. The recorder is the
pinned W36 build. The independent reassembly in job 3447 used
`5f56b15638d2afcf59791a140e54d5d83ad5c5b1`. Its sorted member-list
SHA-256 was `70a11ed765624a53b5c1a2bd4f3c7db42219235c653337c67ce60d637bf1dffa`.

Run from the repository root with Python 3.10+.

```sh
d=benchmarks/m2/alfven/cleaning
p=tests/reference/m2c_oblique_wave/b01-early-w10-20261215
python3 -B "$d/prefix.py" "$p/scalar" "$p/origins" 10 "$p/decision.json"
```

[Decision and per-frame packet hashes](decision.json). This evidence
covers W10 alone. The join to W36 and full-period gate remain open.
