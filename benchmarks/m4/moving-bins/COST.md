# Why individual clocks do not save time with a magnetic field

24 December 2026 · [Method](METHOD.md) · [Results](RESULTS.md) ·
[Earlier cost test](../drift-steps/stages/RESULTS.md)

The open M4 item asks for a speedup of magnetic states at matched accuracy.
**With the present method the best possible result is to break even.** This is
a count, not a measurement of speed.

## The count

The induction correction is one solve over the whole box. It is due whenever
any cell reaches the midpoint of its step. Midpoints of different clocks never
coincide. Take a macro step whose finest clock makes 2^L steps, with cells on
every clock in between.

| | Corrections per macro step | L = 1 | L = 2 | L = 3 |
| --- | --- | ---: | ---: | ---: |
| Individual clocks: one at the start, one per midpoint of every clock | 1 + (1 + 2 + … + 2^L) | 4 | 8 | 16 |
| Equal clocks at the finest step, two Heun stages | 2 · 2^L | 4 | 8 | 16 |

Every correction also needs the flux on all faces, because the defect of every
cell enters the solve. The share of cells on fast clocks does not matter.
This agrees with the parity measured on
[stationary generators](stationary/README.md) at L = 1.

A trial with 512 small cells inside 504 large ones (L = 2) shows it in the
event record: 7,881 of 7,881 faces were solved at each of the eight ticks of a
macro step, also at the four ticks where no face posts its flux.

## Fewer midpoints

The [shared rule](../drift-steps/stages/PLAN.md) lets slow cells use the
midpoints of the fast ones, for two clocks. Extended to more clocks it needs
one correction per fine step and one at the start: 5 instead of 8 at L = 2, and
9 instead of 16 at L = 3. But every cell then has a rate at every fine
midpoint, so equal clocks could use the same rule at the same cost. The gain
would come from the rule, not from individual clocks.

## What a speedup needs

The correction itself has to become local: solve only around the cells that
are due and hold the correction elsewhere. That changes the method. It needs
its own order, divergence and stability checks. Correcting less often is no
way out, because part of the correction damps short waves of the field, and
small cells need that at their own step.

Gas without a field does not have this limit. In one process the solver then
evaluates only the faces that are due and skips the correction.

## Also tried

Starting each solve from the previous solution, with the same residual limit,
on a strong wave with 8³ cells that follow the gas (76 solves with the lattice
preconditioner): 5,121 to 6,256 iterations against 6,148 from zero, depending
on the extrapolation. The best case saves 17%, and more than half of that comes
from stopping the second solve of each correction at the residual of the first.
This is not adopted. The code was a trial and is not in the repository.
