# Steady turbulence of a self-gravitating thin disc

Twelve runs to Ωt = 600 with the cases and limits of the [protocol](PROTOCOL.md), compared with section 3.1 of Riols & Latter (2016), [arXiv:1605.01873](https://arxiv.org/abs/1605.01873).

- **The disc settles into steady turbulence, and its stress balances the cooling.** In all twelve runs α is within 4.4% of the value from the energy balance, for both γ and for Ωτ = 10, 20 and 50. The energy budget closes within 2.5% with 256² cells and within 1.0% with 512². Every limit on this holds.
- **The mean Q fails its limits.** The paper has Q ≈ 2 at Ωτ = 10 and 3 at Ωτ = 50. Here it is 2.5 to 2.6 at Ωτ = 10 and 2.2 to 2.8 at Ωτ = 50, so no trend with the cooling time shows. Six of the 15 checks fail.
- So the roadmap item stays open. No limit has changed.

## Why this does not settle the trend of Q

Q wanders slowly. At Ωτ = 50 it stays alike for 50 to 70/Ω, so the window of 400/Ω holds only three or four independent values.
Three runs that differ only in their first motions (γ = 2, Ωτ = 20, 256²) have a mean Q of 2.57, 3.01 and 3.04. The errors below, from a single run each, are smaller than this scatter.
The limit of 10% between grids is no wider than it either. Table 1 of the paper has Q = 3.02 for this case.

At Ωτ = 10 the difference is clearer. Q forgets within 10 to 15/Ω there, both grids agree within 2%, and all eight quarters lie between 2.44 and 2.64.
The cells here are still 4 to 8 times wider than the paper's.

A [second study](LONG.md) has been registered to answer both points, with four long runs per cooling time and a grid of 1024² cells.

## Results

`tables.py` prints these from [rows/results.json](rows/results.json) and [rows/scatter.json](rows/scatter.json). All averages are over Ωt = 200 to 600.

"Stored" is the change of the stored energy and "gap" the energy that is not accounted for, both over the heat lost to cooling.
"Memory" is the integral of the time correlation of Q up to its first zero, and the error follows from it.

<!-- replay: python3 tables.py -->
| γ | Ωτ | Cells | Seed | α | α/α₀ | Stored | Gap | Worst quarter | Repeated | Limits |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 2 | 10 | 256² | 1 | 0.0219 | 0.983 | +0.2% | -1.9% | -2.0% | 2.6% | hold |
| 2 | 10 | 512² | 1 | 0.0220 | 0.992 | -0.0% | -0.8% | -0.8% | 0.0% | hold |
| 2 | 20 | 256² | 1 | 0.0112 | 1.004 | +2.3% | -1.9% | -2.1% | 2.9% | hold |
| 2 | 20 | 256² | 2 | 0.0110 | 0.994 | +0.9% | -1.5% | -1.8% | 2.9% | hold |
| 2 | 20 | 256² | 3 | 0.0110 | 0.993 | +0.9% | -1.5% | -1.9% | 2.9% | hold |
| 2 | 20 | 512² | 1 | 0.0109 | 0.980 | -1.3% | -0.7% | -0.8% | 0.0% | hold |
| 2 | 50 | 256² | 1 | 0.0046 | 1.026 | +4.2% | -1.6% | -2.2% | 2.9% | hold |
| 2 | 50 | 512² | 1 | 0.0046 | 1.033 | +3.8% | -0.6% | -0.8% | 0.0% | hold |
| 5/3 | 20 | 256² | 1 | 0.0194 | 0.970 | -0.5% | -2.5% | -2.7% | 2.9% | hold |
| 5/3 | 20 | 512² | 1 | 0.0195 | 0.975 | -1.5% | -1.0% | -1.0% | 0.0% | hold |
| 5/3 | 50 | 256² | 1 | 0.0083 | 1.044 | +6.5% | -2.1% | -3.0% | 2.9% | hold |
| 5/3 | 50 | 512² | 1 | 0.0081 | 1.010 | +2.1% | -1.0% | -1.2% | 0.0% | hold |

| γ | Ωτ | Cells | Seed | Mean Q | Quarters | Spread in time | Memory | Error of the mean |
|---|---:|---:|---:|---:|---|---:|---:|---:|
| 2 | 10 | 256² | 1 | 2.56 | 2.50, 2.49, 2.62, 2.64 | 0.21 | 15/Ω | 0.06 |
| 2 | 10 | 512² | 1 | 2.52 | 2.50, 2.51, 2.44, 2.62 | 0.18 | 10/Ω | 0.04 |
| 2 | 20 | 256² | 1 | 2.57 | 2.57, 2.62, 2.47, 2.61 | 0.20 | 20/Ω | 0.06 |
| 2 | 20 | 256² | 2 | 3.04 | 2.75, 3.50, 3.25, 2.65 | 0.41 | 37/Ω | 0.18 |
| 2 | 20 | 256² | 3 | 3.01 | 2.71, 3.15, 3.25, 2.92 | 0.26 | 28/Ω | 0.10 |
| 2 | 20 | 512² | 1 | 2.81 | 2.99, 2.90, 2.59, 2.78 | 0.25 | 25/Ω | 0.09 |
| 2 | 50 | 256² | 1 | 2.57 | 2.23, 2.54, 2.81, 2.69 | 0.23 | 71/Ω | 0.14 |
| 2 | 50 | 512² | 1 | 2.82 | 2.27, 2.35, 3.19, 3.47 | 0.60 | 74/Ω | 0.36 |
| 5/3 | 20 | 256² | 1 | 2.34 | 2.35, 2.33, 2.32, 2.36 | 0.13 | 17/Ω | 0.04 |
| 5/3 | 20 | 512² | 1 | 2.53 | 2.65, 2.50, 2.45, 2.50 | 0.18 | 18/Ω | 0.05 |
| 5/3 | 50 | 256² | 1 | 2.46 | 2.07, 2.38, 2.61, 2.77 | 0.32 | 53/Ω | 0.16 |
| 5/3 | 50 | 512² | 1 | 2.19 | 2.00, 2.03, 2.12, 2.59 | 0.26 | 55/Ω | 0.14 |

| Check of the mean Q | Values | Limit | |
|---|---|---|---|
| γ = 2, Ωτ = 10, 256² | 2.56 | 1.7 to 2.3 | FAILS |
| γ = 2, Ωτ = 10, 512² | 2.52 | 1.7 to 2.3 | FAILS |
| γ = 2, Ωτ = 10, 512² against 256² | 2.52, 2.56: -1.8% | 10% | holds |
| γ = 2, Ωτ = 20, 256² | 2.57 | 2.56 to 2.57, the values at 10 and 50 | holds |
| γ = 2, Ωτ = 20, 512² | 2.81 | 2.52 to 2.82, the values at 10 and 50 | holds |
| γ = 2, Ωτ = 20, 512² against 256² | 2.81, 2.57: +9.6% | 10% | holds |
| γ = 2, Ωτ = 50, 256² | 2.57 | 2.55 to 3.45 | holds |
| γ = 2, Ωτ = 50, 512² | 2.82 | 2.55 to 3.45 | holds |
| γ = 2, Ωτ = 50, 512² against 256² | 2.82, 2.57: +9.8% | 10% | holds |
| γ = 5/3, Ωτ = 20, 256² | 2.34 | 2.56 to 2.57, the values at 10 and 50 | FAILS |
| γ = 5/3, Ωτ = 20, 512² | 2.53 | 2.52 to 2.82, the values at 10 and 50 | holds |
| γ = 5/3, Ωτ = 20, 512² against 256² | 2.53, 2.34: +7.9% | 10% | holds |
| γ = 5/3, Ωτ = 50, 256² | 2.46 | 2.55 to 3.45 | FAILS |
| γ = 5/3, Ωτ = 50, 512² | 2.19 | 2.55 to 3.45 | FAILS |
| γ = 5/3, Ωτ = 50, 512² against 256² | 2.19, 2.46: -11.0% | 10% | FAILS |

## The run that stopped

γ = 5/3 with Ωτ = 10 stopped at Ωt = 111.18, when one cell of ordinary density (0.35) lost all its heat. It was for comparison only.
The paper finds its first fragments in this case. The cell that failed was not part of one: the densest cell had 7 times the mean density at that time, and this one a third of it.

On 30 December a run of the [long study](LONG.md) stopped in the same way, and its last state could be examined. The cell was the fastest place of a jet one cell wide. The fluxes of the reconstructed states took its heat at a rate that did not depend on how much was left, so no shorter step could help. Such a step is now done again with first-order fluxes around the cell. The stopped run then went through that moment with four repaired steps.

The case with γ = 5/3 has been repeated with this change on the same grid and from the same start. It reached Ωt = 600 with 142 repaired steps out of 98 943. Over Ωt = 200 to 600, α is 0.968 of the balance, the gap -3.4% and the mean Q 1.82. The densest cell reached 13 times the mean density for a short time. No fragment lasted. Numbers: [repeated-53-10.json](rows/repeated-53-10.json).

## Run it again

```sh
cargo run --release -p mhd-vector-pot --example sheet-turbulence -- 2 20 512 1 600 100 48 2-20-512-1
python3 judge.py rows/results.json rows/2-10-256-1 ...
python3 tables.py scatter rows/2-10-256-1 ...
```

The runs with 256² cells used commit 533b933fe and those with 512² commit 1705bdaec. On 48 cores the finer ones took 4 to 10 hours each.
The histories with four rows per 1/Ω are among the [raw outputs](../../RAW_OUTPUTS.md). `judge.py` and the scatter need them, the tables do not.
