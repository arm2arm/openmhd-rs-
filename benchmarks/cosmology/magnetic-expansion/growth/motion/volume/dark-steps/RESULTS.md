# Adaptive dark gravity on the expanding magnetic wave

30 December 2026 UTC · [Protocol](PROTOCOL.md) · [Matched controls](MATCHED.md) · [Replay](REPLAY.md)

**The moving magnetic reference now supports individual dark pair
clocks.** At the same finest drift width they used 22.95–24.93%
fewer scheduled pair half kicks, but all 42 endpoint differences
from a finer short-force reference increased. Tighter adaptive
clocks reduced those differences. Keep the synchronized calculation
as the default.

We verified 14 independent controls and 20 trajectories on REANA.
They include two homogeneous boxes, two ordinary synchronized
replays and 16 runs with separate short clocks on the growing mode.
All original planar limits passed. All 484 checkpoint comparisons
reproduced exact bytes within the same executable.

![Clock changes by dark plane and the measured momentum difference for both clock policies](bins.svg)

## Which interactions use individual clocks?

The [expanding volume](../RESULTS.md) contains 512 moving gas cells
and 512 live dark particles in a periodic unit cube, 16% gas,
γ = 5/3 and a transverse comoving magnetic guide. We followed the
0.001 longitudinal mode from a = 1/4 to 5/16 in Einstein–de Sitter
units with G = H₀ = 1. We kept the 32³ compensated TSC field,
softening 1/16 and fully opened reciprocal short tree.

The [optional split](../../../../../../../crates/cosmology/examples/expanding_guide/clock.rs)
keeps gas motion, MHD, expansion, dark PM gravity and every interaction
involving gas synchronized. At each opening the full acceleration on
a particle selects a dyadic bin for short forces between dark particles.
Each pair follows its faster member and kicks both. The
[C1 integrator](../../../../../../../crates/cosmology/src/block/component.rs)
drifts every particle on the finest occupied interval. We store the
slow field separately before adding the short force.

The first adaptive case starts with 128, 256 and 128 particles in
bins 0, 1 and 2. With 32 parent steps, 256 particles move from bin 1
to 2 at interval 24. With 64 parent steps, 128 move at interval 50
and another 128 at 51. The slower bin remains populated on two
symmetry planes. Both homogeneous controls stay at bin zero.
We reproduced every [bin decision](changes.tsv) from the recorded
acceleration, including 147,456 warm adaptive assignments.

## How much accuracy did the coarser pair updates cost?

Each [matched comparison](matched.tsv) holds the MHD steps, short
drift times, initial conditions and gravity model fixed. The uniform
comparison updates every short pair on every dark drift. The reference
uses 32 dark drifts per parent step and updates every pair each time.
It shares the parent clock and spatial errors. The table shows final
RMS vector differences in specific canonical momentum q = a v in
code units, measured against that reference.

| Parent steps | Dark drifts per step | Adaptive q | Uniform q | Fewer pair kicks |
| ---: | ---: | ---: | ---: | ---: |
| 32 | 4 | 1.113 × 10⁻¹⁰ | 1.087 × 10⁻¹² | 22.95% |
| 32 | 8 | 2.698 × 10⁻¹¹ | 4.640 × 10⁻¹³ | 23.32% |
| 32 | 16 | 2.610 × 10⁻¹² | 1.544 × 10⁻¹³ | 23.56% |
| 64 | 4 | 3.024 × 10⁻¹¹ | 5.411 × 10⁻¹³ | 24.01% |
| 64 | 8 | 2.829 × 10⁻¹² | 2.316 × 10⁻¹³ | 24.58% |
| 64 | 16 | 8.038 × 10⁻¹³ | 7.718 × 10⁻¹⁴ | 24.93% |

The adaptive q differences were 10.4–102.3 times the matched uniform
differences. Each comparison also showed larger differences in dark
position and acceleration, gas centroid, gas q, gas acceleration and
the starred field B*. Both adaptive refinements lowered all seven
measures at each parent rate. The [ordinary synchronized](state.tsv)
dark q differences were 5.147 × 10⁻¹² and 2.440 × 10⁻¹² at 32 and 64
steps. Only the tightest adaptive setting improved those two values.
The pair counts alone give no evidence of wall-time speedup.

At 64 parent steps the first adaptive case used 10,656,512 pair half
kicks compared with 14,023,680 at common bin 2. Its [work by level](levels.tsv)
shows substantial cancellation. Bins 1 and 2 contributed +3.549 × 10⁻¹¹
and −2.796 × 10⁻¹¹ to short kinetic work. Bin 0 contributed less than
10⁻³⁹. Their sum was +7.522 × 10⁻¹². The measured schedule separates
contributions of opposite sign in time. Establishing how much of the
endpoint difference comes from that cancellation needs a separate test.

## Physical and numerical checks

Both ordinary runs reproduced every archived physical row.
With common bin zero the split gave identical gas endpoints and
a largest dark q RMS change of 5.14 × 10⁻²⁰ from the ordinary result.
The [full reductions](summary.json.gz) and [uniform controls](matched-summary.json.gz)
retain the following measurements.

- The largest gas and dark growth errors were 1.0674% and 0.0924%
  against the independent two-fluid solution. The largest relative
  change on doubling the parent count was 3.71 × 10⁻⁵ or less.
- The independent volume-force error stayed below 3.08 × 10⁻¹⁶.
  Relative species mass errors were below 1.14 × 10⁻¹⁴. Total
  momentum and net force norms remained below 6.34 × 10⁻²¹ and
  2.50 × 10⁻¹⁹.
- The accumulated [short impulse and work discrepancies](work.tsv)
  stayed below 1.90 × 10⁻¹⁹ and 4.49 × 10⁻²³ respectively. The total
  arithmetic energy ledger closed within 6.62 × 10⁻¹⁸. The separate
  uncorrected gravitational energy defect reached −3.7823 × 10⁻¹³.
- For h = 1/8, the peak h|div B*|/(√a √ρg/4) was below 9.84 × 10⁻¹⁷
  for the least-squares trace and 1.96 × 10⁻¹⁶ for each of the
  arithmetic and limited reconstructed face sums. The largest
  geometric conservation residual was 2.78 × 10⁻¹⁷.

The calculation uses one process, planar symmetry, rectangular moving
cells and smooth compression. General gas and magnetic time bins,
distributed execution, shocks, nonlinear structure formation and
physical gravitational energy closure remain open. No qualification
or historical limit changed.
