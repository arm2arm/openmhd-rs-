# Gas timestep refinement at fixed resolution

20 December 2026 UTC · #9 and #15

The [spatial comparison](RESOLUTION.md) failed even on fixed cells
without gravity. Before changing the reconstruction, repeat that
case at each of 8³, 16³ and 32³. Keep the [crossed magnetic initial
condition](PLAN.md), zero gravity, fixed generators, mean field
(0.25, 0, 0), periodic unit cube, γ = 5/3 and binary64 arithmetic.
The same initial 512 particles are passive. The intervals in the
table are in code units. The final time is 1/128.

| Subdivisions | Synchronization interval | Fast cap | Intervals |
| ---: | ---: | ---: | ---: |
| 4 | 1/2048 | 1/4096 | 16 |
| 8 | 1/4096 | 1/8192 | 32 |
| 16 | 1/8192 | 1/16384 | 64 |

Use both equal fast steps and the same alternating 2:1 gas clocks,
with the slow cap equal to the synchronization interval. Compare
only at times 1/512, 2/512, 3/512 and 4/512. The 4-subdivision
reference at every size and clock must reproduce the archived
trajectory, including the original failed magnetic checks. Run two
independent copies of each new case. Check all clock counts, zero
body-force work, positive states, periodic means, conservation,
the exact test field and the three divergence operators as in
[the original replay](INDUCTION.md). Preserve the 1e−10 magnetic
limit. A smaller timestep alone cannot qualify the method.

In addition to the three sets of maxima, volume-weighted mean
absolute and RMS divergences, compare differences between the
actual magnetic fields at identical cells and times for each pair of
successive time levels. Measure the RMS of the vector difference,
the divergence differences for each operator, and the change in
each peak. Compute log₂ of the consecutive RMS difference ratio
only when both differences are nonzero. Record any missing data
or clock changes as failures. A positive self-convergence order
cannot establish agreement with a physical reference.

Run the release example with
`adaptive-gravity induction-grid-sub8 16 fixed mixed off 4`, replacing
8 by the subdivision count and 16 by the gas side. Pass the same
subdivision count to `induction.py fixed mixed off TRACE --side 16
--subdivisions 8 --norms`. Use a separate trace for each repeat.

## Measurements on 20 December 2026

At solver revision `a90db3a17b` all six new baseline runs reproduced
the twelve earlier controls. Two independent executions of each of
the twelve finer cases agreed byte for byte. All 72 evolved samples
(18 distinct histories at four times) exceeded 1e−10 in each of the
three peak diagnostics. The smallest of those peaks was 3.92e−8.

Across the 24 time comparisons the magnetic vector difference gave
orders between 2.00027 and 2.00840. The RMS difference in the
cell least-squares divergences between subdivisions 8 and 16 was
at most 0.131% of the RMS at 16 subdivisions. Shorter steps leave
nearly the same residual. Field self-convergence alone cannot
validate magnetic transport or the moving mesh.

The following values use **16 subdivisions at time 1/128**. The first
two columns of errors are peaks. The last three refer to the
cell least-squares divergence. The arithmetic face mean gives the
same linear derivative on this fixed regular grid.

| Gas side | Gas clock | Cell LS | Limited face | RMS | Low-mode RMS | Short-mode share of squared RMS |
| ---: | :--- | ---: | ---: | ---: | ---: | ---: |
| 8 | equal | 5.73434e−7 | 1.48444e−6 | 1.89868e−7 | 1.28606e−7 | 100% |
| 8 | 2:1 | 5.73441e−7 | 1.48449e−6 | 1.89872e−7 | 1.28607e−7 | 100% |
| 16 | equal | 3.91004e−7 | 9.44453e−7 | 1.12330e−7 | 8.05655e−9 | 91.10% |
| 16 | 2:1 | 3.90978e−7 | 9.44424e−7 | 1.12333e−7 | 8.05648e−9 | 91.10% |
| 32 | equal | 6.70748e−7 | 2.20809e−6 | 1.34435e−7 | 1.32629e−9 | 74.06% |
| 32 | 2:1 | 6.70783e−7 | 2.20855e−6 | 1.34441e−7 | 1.32621e−9 | 74.06% |

[Independent Fourier reconstruction](magnetic_spectrum.py) solves for
the six quadratic face averages using polynomial moments of 24
neighbours in two Manhattan rings, weighted by inverse distance.
It averages the two incident fits at a shared face. On this lattice
the resulting Stokes derivative and centered derivative have
different Fourier multipliers. Applying the centered divergence to
the Stokes curl of each saved potential predicts the two linear
diagnostics within 3.51e−15. The reconstructed magnetic components
agree within 2.89e−17. The centered curl followed by centered
divergence is a commuting control only. The limited face operator
is nonlinear and remains independently checked in physical space.

Shell index is max |kᵢ| in cycles across the periodic box. Low
modes have index ≤ 2 and short modes have index ≥ N/4. The bands
overlap at index 2 on 8³. The percentage is squared short-mode RMS
divided by squared total RMS. Low-mode error drops while total RMS
grows from 16³ to 32³. Check the spatial reconstruction on individual
Fourier modes before advancing to new coupled tests. Retain the
limiter check and the original failures.

## Reproduction

Run `python3 -B test_time.py -v` and `python3 -B check_time.py` from
this directory. The standard library replay verifies the archived
summary, its connection to the earlier trace digests and norms,
the clocks, all 42 job identities, the orders and Parseval's identity.
It prints the 24 comparisons as CSV. The archive contains reductions
and trace digests. To repeat the field calculation, retain the
original raw traces, job records, errors, checksums and results
from [the spatial study](RESOLUTION.md) and this study. Run
`python3 -B time_study.py ROOT PRIOR 32 mixed` with NumPy for each
side and clock. ROOT uses `SUB-SIDE-CLOCK-REPEAT` folders. PRIOR uses
`SIDE-fixed-CLOCK-off-REPEAT`. The 4-subdivision control adds one
fresh execution to the prior pair. [Spectrum tests](test_spectrum.py)
cover the independent multipliers. All results are in code units.
