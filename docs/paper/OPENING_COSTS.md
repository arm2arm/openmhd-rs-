# Where does the interval opening spend its time?

Supplement to [section 5.3](AI_NATIVE_METHODS_DRAFT.md#53-separating-magnetic-reconstruction-from-the-neighbour-search) · 20 December 2026 UTC

Before the first substep, the solver checks whether the moving Voronoi vertices keep the same defining planes throughout the proposed interval. In the archived 8³ two-rank run, this check took 8.744 s of the 10.345 s opening. On eight ranks, the three later openings spent 75.14% of their combined time in the same phase. These measurements motivate a closer look at the contact predicates.

| Interval | Cells | MPI × workers | Mean opening (s) | Path | Motion | Restaging | Other |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| Initial | 4³ | 2 × 1 | 1.057 | 82.28% | 15.34% | 2.26% | 0.12% |
| Initial | 8³ | 2 × 1 | 10.345 | 84.52% | 12.48% | 2.80% | 0.20% |
| Reopened | 4³ | 4 × 2 | 0.555 | 74.75% | 22.52% | 2.29% | 0.44% |
| Reopened | 8³ | 4 × 2 | 3.108 | 76.82% | 19.56% | 3.15% | 0.46% |
| Reopened | 8³ | 8 × 1 | 2.979 | 75.14% | 22.22% | 2.19% | 0.44% |

## Reading the counters

The [MPICH archive](../../tests/reference/m3_trajectory_halo/7ddb26ba78/mpich.zip) contains two initial runs and three trajectory-halo continuations on an irregular periodic mesh with Lloyd motion. The initial runs save pending fluxes at tick 2. The continuations read the corresponding checkpoint and reopen at relative ticks 3, 7 and 11. The [reduction](opening_costs.py) checks the source, layout, native images and scientific histories. It reads 52 rank observations covering 11 openings. These observations are separate from the 60 timing trials in the manuscript.

At each opening we select the rank reporting the longest opening in `PHASE`. We take all three component times from that rank's `WINDOW` record. Different ranks can be slowest at successive ticks. The table gives mean opening time and each component's share of summed opening time. The denominator excludes subsequent substeps. Percentages can differ from 100% in the last decimal place.

* Path includes trajectory indexing, checking the vertex supports and agreeing on the outcome.
* Motion includes predicting the generator velocities.
* Restaging includes rebuilding velocity-dependent operators and computing the first rates.
* Other is the remaining part of the opening after these three timers.

Each row represents a single allocation. The initial and resumed workloads differ in task count, resident state and number of intervals. These fractions identify work to investigate. They cannot establish a scaling law or the effect of a subsequent code change.

## A sufficient test for excluding a periodic image

Let $d_k(s)$ be the affine relative displacement of a lifted periodic competitor along axis $k$ at normalized time $s$ in $[0,1]$. Let $L_k$ be the box width. At an owner-box corner, twice the bisector slack is the sum of terms

$$
d_k(s)^2 \pm L_k d_k(s) =
\left(d_k(s) \pm L_k/2\right)^2 - L_k^2/4.
$$

Minimizing over time and sign independently on each axis gives a lower bound on every common-time sum. If that sum of minima is strictly positive, no corner can reach the plane. Linearity in position extends the result to the enclosed cell. A collision would give zero slack, so it too is excluded. The [implementation](../../crates/moving-mesh/src/three_d/kinetic/inventory/active.rs) uses exact dyadic distances to the two half-widths. Zero and negative bounds retain the full collision and corner checks. Every raw image is still charged against the plane budget.

The archive predates this shortcut. A matched comparison must check the unchanged histories, restart bytes and work on each layout before comparing the path and complete advance times.
