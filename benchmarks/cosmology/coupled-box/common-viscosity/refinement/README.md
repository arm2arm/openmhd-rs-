# Gas heating falls with resolution but one clock comparison fails

**The [registered joint convergence test](../REFINEMENT.md) failed.**
All 24 trajectories passed the entropy and accounting checks over the
same short expansion interval. Both methods added less heat with each
spatial refinement. Drift passed all three clock comparisons. Limited
linear reconstruction failed on 16³. Keep the longer shock experiment
on hold. The original paired method still fails its local entropy test.

## Measured heat

The entries give total energy dissipated by the exchange in parts
per million of the initial thermal energy on the same grid. Each
case ran from a = 0.25 to 0.2511959383373448. The columns differ
only in how many log intervals reach this common endpoint.

| Reconstruction | Grid | 1 interval | 2 intervals | 4 intervals | 8 intervals | Clock |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Drift | 16³ | 580.687387 | 548.184542 | 532.307100 | 524.580012 | Pass |
| Drift | 32³ | 144.389971 | 128.098203 | 121.445457 | 118.465172 | Pass |
| Drift | 64³ | 20.677695 | 17.910155 | 16.845429 | 16.308670 | Pass |
| Limited linear | 16³ | 34.350590 | 34.545913 | 34.469910 | 34.207347 | **Fail** |
| Limited linear | 32³ | 14.224977 | 14.187040 | 14.152041 | 14.129214 | Pass |
| Limited linear | 64³ | 1.671910 | 1.665723 | 1.660231 | 1.657065 | Pass |

At 16³ the successive absolute changes for limited linear reconstruction
were 0.195322, 0.076003 and **0.262562 ppm**. The rule required both
changes to shrink. Decomposing the same four totals shows a cancellation.
The summed deficits fell from 29.114018 through 28.627004 and 28.176248
to 27.677617 ppm, while heat in excess of those deficits rose from
5.236572 through 5.918909 and 6.293662 to 6.529730 ppm. The last change
in the deficit outweighed the change in excess. Keeping only the two
finer grids would omit the failed comparison.

## Budgets and profiles

Across all 90 intervals, the minimum K/K₀ was 0.999999999999997,
the minimum global thermal ratio was 1.00000723 and the largest CFL
number was 0.542265. The eight overlapping pairs of stdout and exchange
records matched the [original experiment](../rows/) byte for byte.
Heat divided by summed deficits ranged from 1.409 to 1.961 on Drift
and from 1.016 to 1.407 on limited linear. The table below uses eight
intervals. Each profile difference compares 64³ with 32³ after summing
fine gas integrals in pairs and recovering the primitives.

| Quantity | Drift | Limited linear |
| --- | ---: | ---: |
| 64³ central K/K₀ | 1.00031171 | 1.00018802 |
| 64³ global thermal ratio | 1.00007407 | 1.00005841 |
| Maximum absolute density difference | 1.1354 × 10⁻⁵ | 5.6930 × 10⁻⁶ |
| Maximum absolute q difference | 2.0517 × 10⁻⁵ | 1.0235 × 10⁻⁵ |
| Maximum absolute pressure difference | 5.7247 × 10⁻⁷ | 5.8109 × 10⁻⁷ |
| Maximum absolute entropy difference | 8.9002 × 10⁻⁵ | 9.0887 × 10⁻⁵ |

The 64³ initial state omits 0.40944% in unresolved kinetic variance
and 0.03828% in internal energy convexity, each relative to the
initial thermal energy. Their sum is 0.44772%, much larger than the
dissipation measured here. These are differences between smooth and
cell-integrated initial states. They have not been subtracted from the
heating. The largest quadrature sensitivity in the [full
reduction](../../../../RAW_OUTPUTS.md) was 1.25 × 10⁻¹² or less.

## Reproduction and arithmetic

The [receipts](provenance.json) preserve the build at `4e06137454`,
14 Rust and 11 Python controls, 24 trajectories and one subsequent
strict Linux reduction. Each ran separately on REANA. Two interrupted
uploads were completed in their original workflows before starting
the corresponding calculations. The strict reader used the scripts
at `30e26fc2`. Its standard output is archived as [JSON](../../../../RAW_OUTPUTS.md).
A successful reduction produced the report with `passed: false`.

From the parent directory, `python3 -B refinement.py refinement`
returns status 1 with the measured failure on the Linux baseline.
On the original macOS replay this command instead stopped at
[Drift, 64³, eight intervals](../../../../RAW_OUTPUTS.md), step 7,
plane 61. The implementation of the fractional power in the entropy
bound changed the bound by 6.62 × 10⁻²⁴. Subtracting the nearly equal
thermal energy amplified this difference. The reconstructed root
was 0.4591592115450 versus 0.4591592116942, outside 10⁻¹⁰.

For an independent replay with another math library, use
`python3 -B refinement.py --portable refinement`. This still returns
status 1 for the clock failure. It checks the original base quantities
and requires the recorded bound to come from one of the two binary64
values bracketing the power evaluated at 80 decimal digits with the
actual binary64 operands. It checks heat and deficit exactly, then
recomputes the exchange, including the root, with the original limits.
All 3,360 records and all decisions agreed with the Linux reduction.
The largest absolute difference in any reported number was below
4.17 × 10⁻¹⁷. The [four portable and eleven earlier reader controls](../portable-tests/provenance.json)
all passed on REANA. The earlier 24-case review reproduced its
original JSON byte for byte.
