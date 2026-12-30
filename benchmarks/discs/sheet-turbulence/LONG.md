# Does the mean Q depend on the cooling time?

Registered on 30 December 2026, after the [first twelve runs](README.md) and before any run below.

The first runs left two questions about Q. It wanders so slowly that one run of 400/Ω does not fix its mean at Ωτ = 50. At Ωτ = 10 it stays near 2.5, where Riols & Latter (2016) have 2 on a grid with cells 4 to 8 times smaller.

## Runs

All have γ = 2 and the case of the [protocol](PROTOCOL.md), with `split-heat`: the gas conducts its heat in steps of its own, or the finest grid would need far more steps.

**A. Many starts.** 256² cells, Ωτ = 10, 20 and 50, seeds 1 to 4, to Ωt = 1500. Averages over Ωt = 300 to 1500.

**B. Finer grids.** Ωτ = 10. The gas of A with seed 1 goes on with 512² cells for 200/Ω, and from there with 1024² cells for 150/Ω. Each cell passes its gas on to four. The paper checked its runs with 1024² cells.
Averages over the last 100/Ω of each.

## Limits

| Measure | Limit |
|---|---:|
| Every run of A: gap, stored energy and α against α₀ | 10% each |
| Every run: budgets of mass, momentum and energy per area | 1e-10 |
| Every run: repeated steps | 5% |
| A: Q at Ωτ = 10, mean of four starts | 1.7 to 2.3 |
| A: Q at Ωτ = 50, mean of four starts | 2.55 to 3.45 |
| A: Q at 50 less Q at 10, over its standard error from the scatter of the starts | more than 2 |
| B: Q with 1024² cells | 1.7 to 2.3 |
| B: Q with 1024² against 512² cells | 10% |

The ranges of Q are those of the protocol. The first runs make it likely that Q at Ωτ = 10 fails again on the coarse grid.
The mean over 100/Ω in B has an error of about 0.1, from the spread and memory of the first runs.

## What follows

[long.py](long.py) computes the verdict. The failures of the first runs stay on record whatever comes out.
If the third limit on Q holds, this disc has the paper's trend. If the grids agree and Q stays above 2.3, the cells are not the reason for the difference.
