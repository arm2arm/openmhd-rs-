# A local estimate of the two shock fronts improves mass transfer

**Reconstructing density, velocity and pressure together reduced
the sum of absolute face mass errors by 85–99% across six tiles.**
Two estimates of the front position passed the pooled main and
wider screens on every tile. Two alternatives that matched the
existing gas integrals failed on every tile in the wider window.

These are fixed-trajectory comparisons. The [live runs](live/README.md)
then tested the two qualifying estimates with feedback and found a
pressure problem on the quiet mesh.

![Transfer errors and their upstream, cut and downstream contributions](joint.png)

## What changed

The [earlier pressure comparison](../pressure/README.md) found that
changing pressure alone left too much inward transfer during recovery.
Here the [local model](METHOD.md) detects converging streams from
neighbouring gas states at startup. It infers the common normal,
postshock state and speed from the ideal gas jump. **Area** estimates
the initial impact plane from projected face areas. **Margin** uses
the midpoint between the nearest opposing gas centroids. Both clip
each moving polygon at their inferred front positions and integrate
a shared HLLC flux over its parts.

**Balanced** adjusts the Area profile to reproduce each incident
cell's mass, momentum and energy. **Mixed** makes that adjustment
only in cells crossed by a wave, keeping the native reconstruction
on pure sides. Area and Margin use the initial stream model directly.
Their common face flux conserves the transferred quantities, but
their reconstructed profiles need not integrate to the live cell
averages. All four models are confined to tests.

## Results on the same faces and clocks

We measured transfer into the central 128 labels. Errors are
relative to the exact instantaneous moving-face flux, summed with
the gas half-step weights and divided by 128 h³ at unit density.
A positive sign adds excess mass. The table gives signed error and
the sum of absolute face errors, averaged over three tiles, for
steps starting in the wider interval 0.30 ≤ s t / h < 0.65.

| Flux | Original signed | Original absolute | Quiet signed | Quiet absolute |
|---|---:|---:|---:|---:|
| Native | −0.032072 | 0.166138 | −0.008189 | 0.223968 |
| Area | −0.001013 | 0.010784 | −0.000052 | 0.002592 |
| Margin | −0.000110 | 0.016476 | +0.000114 | 0.002269 |
| Balanced | +0.072416 | 0.083220 | +0.071614 | 0.071813 |
| Mixed | +0.085906 | 0.092701 | +0.114452 | 0.114519 |

The [registered rule](PROTOCOL.md) requires at least 20% less
error in **both** the magnitude of the signed sum and the sum of
magnitudes on each tile. Counts below cover the pooled comparisons
and each wider face class. The combined decision uses the main
and wider pooled columns.

| Method | Earlier | Main | Recovery | Wider | Upstream | Cut | Downstream |
|---|---:|---:|---:|---:|---:|---:|---:|
| Area | 6/6 | 6/6 | 6/6 | 6/6 | 6/6 | **5/6** | 6/6 |
| Margin | 6/6 | 6/6 | 6/6 | 6/6 | 6/6 | **5/6** | 6/6 |
| Balanced | 6/6 | 6/6 | 6/6 | **0/6** | 6/6 | 0/6 | 6/6 |
| Mixed | 6/6 | 6/6 | **0/6** | **0/6** | 6/6 | 0/6 | 0/6 |

* The earlier interval ends at 0.30 and the main interval ends at
  0.55. Recovery spans 0.55 to 0.65. Quiet tiles have no cut or
  downstream faces in the earlier interval, and no upstream or
  cut faces in recovery. The only earlier downstream sample,
  original tile 155921, fails for Margin with just 9.55% improvement.
* On that same tile wider cut-face signed error changed from
  +0.000180 to −0.001358 and −0.000347 for Area and Margin. The
  absolute errors fell by 87.4% and 65.1%. The small native signed
  sum hid cancellation. The two adjusted profiles instead overshoot
  on cut faces in both main and recovery, losing the cancellation
  between the two intervals in the pooled result.
* Area and Margin respectively reduced the wider pooled absolute
  error by 92.2–99.0% and 85.1–99.1% across tiles. The mean absolute
  plane errors were 0.00976 h and 0.01499 h on the original mesh,
  0.00110 h and 0.00096 h on the quiet mesh. A **diagnostic only**
  combining the inferred gas with exact shock cuts had absolute
  mass error below 3.21 × 10⁻¹⁵ on all six wider selections. Exact
  positions never entered the candidates or their eligibility.

## Scope and checks

All ten controls and six profiles ran separately on REANA.
All 129 steps matched the pressure archive. Both estimates covered
all 174,712 boundary face evaluations. Of these 153,867 touched
a mixed cell under Area. No positive adjustment failed. Maximum
partition, volume, matched-integral and ownership-reversal residuals
were 4.45 × 10⁻¹⁶, 2.67 × 10⁻¹⁴, 2.67 × 10⁻¹⁵ and 2.42 × 10⁻¹⁵.
Replaying the native HLLC rows gave zero difference.
[Reproduce the measurements](REPRODUCE.md), including the per-stage
momentum and energy errors and all empty selections.

The [periodic gas test](../planar/PROTOCOL.md) has N = 96, h = 6/N,
box 6 × 8h × 8h, binary64, γ = 5/3, incident density and speed 1,
pressure 0.6, gravity 10⁻¹² and Courant number 0.3. The two meshes
have offsets up to 0.20 h and 0.02 h. The six [undamped archive
disagreements](../README.md#six-archive-comparisons-failed) and
[strong-field limitation](../../DAMPING.md) remain. There is no
magnetic field here and no change to any production setting.
