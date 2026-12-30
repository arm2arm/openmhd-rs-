# The Drift axial rate changes sign with the incoming magnetic state

**At t = 1/16, only Drift faces on the Drift state gave a positive
fine minus coarse axial rate.** Both predictors gave that sign.
The same faces on the Local state gave a negative rate. Local and Jump
faces gave negative rates on both states, even with Drift's predictor.

![Paired axial rate differences and effects of switching the incoming field or predictor at t = 1/16](reciprocal.png)

## Which change matters?

Here D stands for Drift and L for Local. Read the incoming magnetic
state first and the predictor rule second. Each entry is 1000 times
the N = 32 minus N = 16 rate of change of the axial ratio over one
forward interval beginning at t = 1/16.

| Magnetic face rule | DD | DL | LD | LL | Incoming effect | Predictor effect |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Drift | +0.1205 | +0.1420 | −6.8109 | −6.8046 | +6.9390 | −0.0139 |
| Local | −6.1973 | −6.1390 | −9.5880 | −9.5586 | +3.4052 | −0.0438 |
| Jump | −12.5461 | −12.4570 | −21.4029 | −21.3267 | +8.8633 | −0.0827 |

The last two columns average over the two orders of changing from
LL to DD. Their sum recovers DD minus LL. Changing the predictor
alone moved these rates by at most 0.090 in either state. Changing
the input state alone moved them by at least 3.390 with either
predictor. The differences between these conditional effects were
below 0.029 for every face rule.

The earlier [trajectory comparison](../phase/README.md) found
positive **accumulated** axial separation with Drift. The printed
separation was much larger. These new **rates** answer a different
question. They locate sensitivity in the magnetic field already
present at that time and in the current face rule. They cannot
establish when that field acquired the discrepancy, recover a
full crossing or qualify Figure 15 agreement.

## The face target and the two corrections

Use Drift as the incoming state and predictor for the following
table. The first two columns are the percentages of each target
increment outside the range of the measured discrete curl. The
remaining columns show signed axial rate differences in the same
units as above, holding the raw Drift curl fixed. Projection gives
the change in projecting the target onto the curl range. Screen
is the remaining change from that projection to the two-pass field.

| Time | Rule | Outside at 16 | Outside at 32 | Face | Projection | Screen | Net |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | Drift | 0.1294% | 0.1234% | +1.7661 | +1.6979 | +0.0106 | +3.4745 |
| 0 | Local | 1.8880% | 1.8989% | +1.7581 | +5.3849 | +0.0248 | +7.1678 |
| 0 | Jump | 1.6608% | 1.6778% | −8.1757 | +3.1689 | −0.0182 | −5.0249 |
| 1/16 | Drift | 0.1085% | 0.0883% | −0.1693 | +0.2644 | +0.0254 | +0.1205 |
| 1/16 | Local | 1.8478% | 1.8301% | −4.4090 | −1.8329 | +0.0446 | −6.1973 |
| 1/16 | Jump | 1.6257% | 1.6230% | −12.3516 | −0.2275 | +0.0330 | −12.5461 |

At 1/16 the Drift target alone has a slightly negative rate
difference. Its projection reverses the sign. Local has a more
negative target contribution and its projection makes that
difference larger. For the Drift face rule the incoming state
effect of +6.9390 comprises +6.5457 at the face target, +0.3903
in projection and +0.0030 in residual screening. Most of the
sensitivity to earlier history is already visible at the target.

The same three treatments also ran with their own native raw
potential rates. This gives another split of the same response,
starting from the curl of the unscreened potential update,
including the face electromotive term. Here correction includes
the **entire** change from that raw curl to the screened field.
It can be large even when residual screening in the target decomposition
is small.

| DD at 1/16 | Raw | Two-pass correction | Native net |
| --- | ---: | ---: | ---: |
| Drift | −39.8359 | +39.9564 | +0.1205 |
| Local | −39.9081 | +33.7108 | −6.1973 |
| Jump | −39.8043 | +27.2582 | −12.5461 |

Across the new probes the largest difference between a treatment's
raw curl and the common one was 4.655 × 10⁻⁵ of field scale or less
in any cell. The largest final difference was below 3.865 × 10⁻¹⁰.
Using each treatment's own raw rate moved the fine minus coarse
axial rate by less than 0.000005 in the table units. Both splits
retain the [earlier failed raw-identity control](../same-state/PROTOCOL.md#first-control-stop-and-independent-common-curl).

## Energy and translation

For DD at 1/16 these are the individual rates per crossing with
no factor of 1000. Drift loses less energy. The fine-grid
translation rate is larger for Drift than for either alternative
during this one interval. The rate includes fractional sampling
of the shifted seed.

| Rule | Energy at 16 | Energy at 32 | Translation at 16 | Translation at 32 |
| --- | ---: | ---: | ---: | ---: |
| Drift | −0.003156 | −0.001863 | +0.05860 | +0.11000 |
| Local | −0.471682 | −0.343245 | +0.07739 | +0.09736 |
| Jump | −0.487333 | −0.354422 | +0.07071 | +0.08837 |

## Next comparison

The [earlier Local history](../phase/README.md#when-the-difference-appears)
first reversed its axial ordering at t = 12/1024. Save matched
Drift and Local states immediately before and after that time.
Test whether switching the incoming state there changes the
signed face target or its projection first. Keep both screened
passes and record the per-cell axial changes on the same cells.
This would distinguish a change already present in the incoming
magnetic structure from one triggered by the current face rule.

## What changed in each comparison

The [earlier Local experiment](../same-state/README.md) held a
single incoming Local field and Local predictor fixed on each mesh.
Here we also use the Drift field and its predictor, then switch
one at a time. Every comparison uses the same Drift gas, HLLD
material traces and fixed periodic Voronoi mesh on its own grid.
The first letter names the incoming magnetic state, including A
and the cleaning scalar. The second names the magnetic predictor
rule evaluated **on that state**. For example, DL starts from
Drift and applies the Local predictor. All three correctors in
that probe see precisely that same predictor.

The [registration](PROTOCOL.md) specifies intervals 1/1024 and
1/2048 on N = 16 and 32. The domain is 1 × 1 × 2 and gas moves
at (1,1,2) in the initial conditions. The [original setup](../../PROTOCOL.md)
supplies units, field scale, EOS and boundary conditions. As
before, reconstruct the missing auxiliary grid origin by the
analytic bulk displacement. The one-step probes begin at 0 and
1/16, the only archived times with complete paired fields.
At 0 both states are identical, so there are only two distinct
predictors and no incoming-state effect.

The plotted axial observable is the cell mean of the absolute
component along (−1,0,2)/√5 divided by the initial RMS field on
that grid. Energy is the ratio of mean squared fields. Translation
uses mean vector distance from the curl of the shifted sampled
initial potential divided by 0.001. It includes sampling phase.
Each rate divides a change by that grid's interval. Differences
subtract the coarse rate from the fine one.

## Verification

The [test-only observer](../../../../../crates/mhd-vector-pot/src/moving3/frozen_tube/faces/recovery/common.rs)
regenerated every paired frame byte for byte. Drift with both
its own incoming field and its predictor reproduced the coupled
predictor, fluxes, targets, accepted potential and magnetic field.
The [independent comparison](compare.py) also checks the first
Drift fluxes and field moments against the archived stages,
the entering field hashes at both times and the equality of all
opening fluxes under each isolated change of predictor. It replays
the entire earlier Local report.

All eight Rust and ten Python controls, eight paired probes and one
comparison passed on REANA. Each probe requested four CPUs, four Rayon
workers and 16 GiB. Receipts reported one processor, so these runs
supply no scaling evidence. The [measurement records](measurements.json),
[complete report](report.json), [workflow receipts](runs.json) and
[replay guide](REPLAY.md) cover the inputs, the interrupted transfer
recovery and all signed rates. The production method and numerical
limits are unchanged.

The first Drift field moments reproduced exactly. The largest
prior-state discrepancy was below 1.85 × 10⁻¹⁴. The independent
Fourier prediction agreed with all native final fields within
6.22 × 10⁻¹⁵ of field scale. The maximum exchange error was below
2.24 × 10⁻¹⁶ and the largest reported solve residual below
2.63 × 10⁻¹⁴. Gas pressure and density stayed positive and
the saved gas totals passed their conservation checks. The report
preserves the RMS linear least-squares trace, arithmetic shared-face
and limited shared-face divergences for every common-raw field.
Their respective maxima were 1.3844 × 10⁻⁴, 1.3844 × 10⁻⁴ and
2.7458 × 10⁻⁴ in code units. The archived replay reproduced every
parsed value.
