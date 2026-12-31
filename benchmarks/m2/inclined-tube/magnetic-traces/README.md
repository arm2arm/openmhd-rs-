# The magnetic jump drives the early change in both tube observables

At N = 16, replacing the jump in the magnetic field across each face
reduced magnetic energy retention from 99.9783% to 97.3570%. The axial
ratio rose from 0.5104 to 2.9523 in units of 10⁻³. Replacing both
magnetic traces gave almost the same two numbers. The extra energy
loss moved the simulation closer to Figure 15, while the axial
component grew too much. **At N = 32, Jump and Both reached the
published energy stroke. No variant reduced the axial error there.**

![Energy and axial ratios for each treatment at both grid sizes with the published reading intervals](traces.png)

## How the comparison holds the gas fixed

The [earlier paired replays](../face-replay/README.md) compared two
whole face methods. Here Drift supplies the complete gas trajectory
including both stages of every step on a fixed periodic N × N × 2N
cubic mesh. Each replay evolves its own vector potential and cleaning
scalar with the same two-pass correction. The [test observer](../../../../crates/mhd-vector-pot/src/moving3/stage/tube.rs)
recovers the original Drift density, velocity and pressure at each
face. It changes only the magnetic vectors entering the Riemann solve.
The normal field is still set to the two-sided mean. The bulk shift
is zero and the pressure blend gives full HLLD weight on every replay
face. Admissibility checks stay active.

For a pair of line traces L and R, Mean replaces (L + R)/2 with the
Compact average while keeping R − L. Jump replaces R − L with the
Compact difference while keeping the line mean. The Both replay
uses the unmodified Compact magnetic pair. The [protocol](PROTOCOL.md) fixes
the settings, checks and comparisons.

## Results at t = 1/16

Energy is a percentage of the initial magnetic energy. Axial is 1000
times the mean absolute component along (−1,0,2)/√5 divided by the
initial RMS field. The [published readings](../figure-15/README.md)
come from Springel, Mayer & Pakmor (2026), [Figure 15](https://arxiv.org/abs/2609.35989v1),
adapted under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The printed stroke indicates reading precision.

| Magnetic traces | N = 16 energy | N = 16 axial | N = 32 energy | N = 32 axial |
| --- | ---: | ---: | ---: | ---: |
| Figure 15 | 96.745299 | 0.951723 | 98.391597 | 1.116968 |
| Drift | 99.978295 | 0.510385 | 99.985975 | 0.517633 |
| Mean | 99.978267 | 0.517166 | 99.985953 | 0.498998 |
| Jump | 97.357018 | 2.952325 | 98.362247 | 1.926509 |
| Both | 97.357064 | 2.952429 | 98.362264 | 1.990658 |

At N = 16 only Mean reduced both absolute gaps, and neither observable
entered the printed stroke. Its mean vector error against the translated
discrete seed rose from 0.00517 to 0.01381 in units of field scale.
The Both replay differed from the earlier Field case by −3.40 × 10⁻⁹ in retained
energy fraction and +8.62 × 10⁻¹¹ in the unscaled axial ratio.
At N = 32 these differences were −1.79 × 10⁻⁹ and +8.07 × 10⁻¹¹.
The magnetic reconstruction alone reproduces nearly the full
change between methods in these two observables. Neither Mean
nor Jump improved both absolute errors on both grids.

The full [N = 16](short-16.json) and [N = 32](short-32.json) records
give the finite-volume target and recovery terms separately. For
example, at N = 16 Jump lost 2.64269 percentage points through the
target and another 0.00030 points on recovery. Its RMS divergence
was (8.194, 8.194, 15.910) × 10⁻⁵ in field per code length, using
the least-squares trace, arithmetic faces and limited faces respectively.

## Why similar energies can conceal different fields

The [field comparison](INTERACTION.md) forms S = Mean + Jump − Drift
cell by cell using the final B vectors. It measures the difference
between Both and S separately from the nonlinear effect of measuring
their energy or absolute axial field. At N = 16 Mean alone changed B
by 2.91% of its initial RMS, Jump by 4.15%. Both differed from S
by 1.41%. The scalar interaction in retained energy fraction was only
+7.37 × 10⁻⁷. The field evolution contributed −3.9186 × 10⁻⁴ and
squaring the fields contributed +3.9260 × 10⁻⁴. At N = 32 the same
two contributions were −6.8758 × 10⁻⁴ and +6.8797 × 10⁻⁴, leaving
+3.86 × 10⁻⁷ even though Both differed from S by 2.15% of the
starting RMS field. See the [N = 16](interaction-16.json) and [N = 32](interaction-32.json)
reductions for both observables.

## Which part of the jump matters?

A [separate N = 16 diagnostic](axis/README.md) split the tangential
jump using the known tube axis. Changing only the component
perpendicular to that axis retained 97.4223% of the energy and
produced an axial reading of 0.9408 in the table units. It reduced
both errors relative to Drift and placed the axial reading inside
its printed stroke. Its translation error more than tripled. The
component along the projected axis produced a much larger axial
reading of 3.0952 with little additional energy loss.

The known direction is specific to this initial condition. A useful
next comparison would freeze the accepted induction targets and
measure how much axial signal enters when each target is recovered
as a curl. In the perpendicular case recovery contributed 0.7163 of
the final 0.9408. A general method must avoid assuming the tube axis.

## Checks and limits

The [manifest](runs.json) and [replay guide](REPLAY.md) identify
the source, executable, individual jobs and raw hashes. Eight Rust
controls, four reader controls, six paired replays and four reductions
verified on REANA. Maximum recovered cell pressure mismatch was below
4.45 × 10⁻¹⁶, the independent target discrepancy below 2.43 × 10⁻¹⁶
of field scale and the true solve residual below 2.59 × 10⁻¹⁴.
The separate directional probe has its [own twelve receipts](axis/runs.json).

This comparison covers one short interval on two regular grids.
Production methods and acceptance thresholds are unchanged.
Agreement with Figure 15 remains open.
