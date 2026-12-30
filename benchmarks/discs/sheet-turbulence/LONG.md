# Does the mean Q depend on the cooling time?

Registered on 30 December 2026, after the [first twelve runs](README.md) and before any run below.

The first runs left two questions about Q. It wanders so slowly that one run of 400/Ω does not fix its mean at Ωτ = 50. At Ωτ = 10 it stays near 2.5, where Riols & Latter (2016) have 2 on a grid with cells 4 to 8 times smaller.

## Runs

All have γ = 2 and the case of the [protocol](PROTOCOL.md), with `split-heat`: the gas conducts its heat in steps of its own, or the finest grid would need far more steps.

**A. Many starts.** 256² cells, Ωτ = 10, 20 and 50, seeds 1 to 4, to Ωt = 1500. Averages over Ωt = 300 to 1500.

**B. Finer grids.** Ωτ = 10. The gas of A with seed 1 goes on with 512² cells for 200/Ω, and from there with 1024² cells for 150/Ω. Each cell passes its gas on to four. The paper checked its runs with 1024² cells.
Averages over the last 100/Ω of each.

## Change of 30 December, 10:30 UTC

Run `10-256-4` stopped at Ωt = 237.66. One cell of the fastest column of a jet lost all its heat, and no shorter step helped. No average had been looked at. The other eleven runs went on.

The program now does such a step again with first-order fluxes through the faces of that cell, as [Lemaster & Stone (2009)](https://arxiv.org/abs/0809.4005) do for a cell that would lose its mass. Where gravity's work on the passing gas falls short of the work of its force, the warmer neighbours pay the difference. All budgets stay closed. A step without such a cell is the same bit by bit.

- `10-256-4` starts again with the new program.
- A run that has not lost a cell keeps its result. Its count of halved steps shows this: 1, from the first step of all.
- B continues from `10-256-1` repeated with the new program, because a checkpoint opens only in the program that wrote it. Its history must agree with the first one digit by digit.
- The histories of the new program count the repaired steps. They share the limit of the repeated ones.

No limit changed.

By 11:30 UTC `50-256-2` and `50-256-3` had stopped in the same way at Ωt = 166.7 and 276.3. Three others had halved more than the first step: `10-256-2`, `10-256-3` and `50-256-4`. By the rule above all five start again with the new program. No average had been looked at.

At 12:14 UTC the repeated `50-256-2` had stopped again, at Ωt = 166.89. One cell at the edge of a dense arm had kept 6e-6 of the mean density. That is more than nothing, so the first change did not act, but a viscous step has to be shorter the emptier the thinnest cell is. The program now also repeats a step that leaves a cell with less than a tenth of the density of its thinnest neighbour. With this the run goes on, and up to its first repaired step its table is the same as before.

- `50-256-2` starts again with this program.
- `50-256-1` stopped at Ωt = 809.1 a little later, with the first program, and starts again with this one too.
- B uses this program too, after `10-256-1` has been repeated with it.
- The other runs go on. One that stops starts again as well.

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
