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
