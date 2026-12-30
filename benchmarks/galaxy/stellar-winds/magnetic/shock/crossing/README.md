# How the central magnetic shock error forms

**Reducing the initial cell offsets improves Bz/ρ on all three new
meshes, at a cost in Bz accuracy.** At N = 192 the mean absolute
error in the core ratio fell from 1.322% to 0.996%. The Bz error in
the same window more than doubled, from 0.092% to
0.203%. Keep both initial meshes in comparisons and keep the usual
sharing of magnetic heat. All solver defaults and limits stay in place.

The nearest cells acquire excess entropy while the numerical shock
is forming. They end up underdense. Bz then lies close to the exact
field, so the low density leaves Bz/ρ too high. Keeping heat local
during formation improves the ratio in those particular cells but
increases its mean absolute error across the core.

![Errors at three spacings and the tradeoff in field accuracy](offsets.png)

## Does the previous result repeat?

Each row pairs the original moving mesh with offsets up to ±0.20 h
in each coordinate and a quiet start with those same random offsets
scaled to ±0.02 h. The entries give volume-weighted mean absolute
cell errors (MAE) in F = Bz/(0.8ρ), in percent. The last column
gives relative improvement at N = 192. Seed 11 repeats the
[earlier comparison](../core/README.md) and is excluded from all
three-tile summaries and plots.

| Tile seed | N = 96 original → quiet | N = 144 | N = 192 | Improvement |
|---|---:|---:|---:|---:|
| 11, replay | 2.207 → 1.810 | 1.591 → 1.246 | 1.305 → 0.984 | 24.58% |
| 104729 | 2.223 → 1.815 | 1.617 → 1.249 | 1.312 → 0.989 | 24.65% |
| 130363 | 2.280 → 1.821 | 1.629 → 1.259 | 1.338 → 0.995 | 25.60% |
| 155921 | 2.202 → 1.828 | 1.608 → 1.261 | 1.316 → 1.002 | 23.83% |

All three held-out seeds pass the [registered screen](PROTOCOL.md).
Core F MAE fell at every spacing, by at least 20% at N = 192.
The next table gives the paired changes there, in percentage points.
Negative values mean lower errors. K = p/ρ^γ is the entropy proxy.
The screen allows increases up to 0.1 percentage point in core K,
primary p and primary Bz MAE. Core Bz is a separate comparison.
Its repeatable penalty requires keeping the original mesh.

| Seed | Core F RMS | Core K MAE | Primary p MAE | Primary Bz MAE | Core Bz MAE |
|---|---:|---:|---:|---:|---:|
| 104729 | −0.4490 | −0.5356 | −0.0509 | +0.0510 | +0.1121 |
| 130363 | −0.5001 | −0.5673 | −0.0483 | +0.0489 | +0.1058 |
| 155921 | −0.4569 | −0.5172 | −0.0488 | +0.0528 | +0.1145 |

We used the [guarded, damped rotating return](../precision/PROTOCOL.md)
in the carried-field model. Two streams with unit density and speed,
p = 0.6 and central Bz = 0.8 collide head-on. The periodic box has
sides 6, 8h and 8h, with h = 6/N, dimensionless binary64 states,
γ = 5/3 and μ₀ = 1. The planar jump gives ρ* = 1.87534351,
p* = 1.93699641, Bz* = 1.50027481, K* = 0.67919441 and front speed
s = 1.14240866. F should be one on both sides. At t = 0.6 the core
and primary windows contain cells with centroid distance from the
midplane below 0.3 s t and 0.6 s t, respectively. All regional errors
use cell-volume weights. Each tile contributes equally to the summary.

## The first shock crossing

![Paired signed errors at six stages of the collision](histories.png)

Using original cell IDs, we followed the two columns nearest the
midplane (nominal |x| = 0.5 h) and the next two (1.5 h). Each
pair contains 128 labels. Their moving volumes exchange mass with
neighbours. The following signed errors give each label equal
weight. The comparison brackets the first accepted gas substep
where a centroid enters |x| ≤ s t. The numerical front has finite
width, so cells already change before this analytic crossing.

On **every nearest label** at all three spacings and all three new
seeds with normal sharing, K was already above K* before crossing,
F was low just after crossing and high by two spacings of front
travel. Across these labels, the smallest pre-crossing K excess
was 6.89%. The late F excess persists even though its contribution
to a fixed spatial window declines with resolution.

At N = 192 the following values are signed percentages. K uses
the downstream reference throughout, starting at −11.66%.
The mean times of the nearest pair's before and after samples
were 0.00870 and 0.01076 originally, 0.00824 and 0.01190 with
reduced offsets. The time of crossing can differ between paired IDs.

| Nearest pair | Original F | Quiet F | Original K | Quiet K |
|---|---:|---:|---:|---:|
| Before crossing | −9.13 | −9.66 | +12.08 | +12.89 |
| After crossing | −10.68 | −12.28 | +13.72 | +15.31 |
| Shock travel ≥ 2 h | +10.98 | +11.26 | +15.67 | +13.22 |
| Shock travel ≥ 4 h | +7.90 | +8.15 | +13.29 | +12.25 |
| Endpoint | +8.12 | +6.75 | +13.01 | +12.05 |

At the endpoint the original pair's mean density error was −7.43%
while Bz was +0.079% and p was −0.643%. With reduced offsets they
were −6.69%, −0.393% and −0.160%. The next pair had a smaller F
excess, +2.53% originally and +1.86% with reduced offsets.
The quiet start had a larger nearest-pair F error through four
spacings. Its eventual gain there develops later.

### Separating gas transport and magnetic heating

In the exact jump ln(K*/K₀) = 0.12398. For the original nearest
pair at the endpoint, the cumulative change in ln K from gas
transport alone was +0.19135 and the contribution from magnetic
heat was +0.05488. With less jitter the changes were +0.21028
and +0.02746. The gas contribution already exceeded the exact
jump before the analytic crossing (+0.18118 and +0.19697).
It includes entropy transported into or out of a changing volume
as well as shock dissipation. A signed heat change includes both
heating and cooling.

The table resolves the change in mean ln F on **the same IDs** at
N = 192, quiet minus original. Entries are 100 times natural-log
increments. The first four terms add to the last column to rounding,
using the [registered identities](PROTOCOL.md#first-crossing).
These are signed contributions, separate from the MAE comparisons.

| Pair and event | Δln Bz | −Δln p / γ | Gas / γ | Heat / γ | Δln F |
|---|---:|---:|---:|---:|---:|
| Nearest, after crossing | +2.634 | −5.263 | +1.175 | −0.339 | −1.793 |
| Nearest, 2 h | −1.503 | +3.041 | +1.231 | −2.509 | +0.260 |
| Nearest, endpoint | −0.472 | −0.291 | +1.136 | −1.645 | −1.273 |
| Next, endpoint | −0.007 | −0.136 | −0.076 | −0.433 | −0.652 |

Less magnetic heating outweighs the increased gas contribution
to nearest-pair entropy. The Bz undershoot also lowers F. The
identity accounts for the change without assigning independent
causes to quantities that evolved together.

## What if cells keep their early heat?

For each N = 192 mesh we changed only the distribution of booked
magnetic heat. Each cell kept its own signed payment until the
first outer endpoint at or beyond 2 h / s. We then restored the
usual sharing by mass over two neighbour rings. The energy floor,
deferred account, force, damping and pressure-ratio watch stayed
active. The gas and field subsequently evolve together.

![Tracked and remaining cell contributions to core error](placement.png)

The three new seeds give the following averages in percent.
Bias averages signed cell errors. MAE averages magnitudes first.

| Initial offsets and early heat | Core F bias | Core F MAE | Core K MAE | Core Bz MAE | Primary p MAE | Primary Bz MAE |
|---|---:|---:|---:|---:|---:|---:|
| Original, shared | +0.763 | 1.322 | 2.192 | 0.092 | 0.260 | 0.095 |
| Original, local | +0.755 | 1.502 | 2.290 | 0.114 | 0.262 | 0.107 |
| Quiet, shared | +0.621 | 0.996 | 1.651 | 0.203 | 0.211 | 0.146 |
| Quiet, local | +0.615 | 1.301 | 2.087 | 0.137 | 0.212 | 0.117 |

Local heat increased core F MAE on the quiet mesh by +0.3131,
+0.3018 and +0.3006 percentage points, in tile order. All three
exceed the 0.2 point flag. On the original mesh, +0.1862, +0.1790
and +0.1740 fall short of that flag despite their common direction.
The signed biases actually decreased in all six comparisons.

A follow-up decomposition of the archived endpoint explains the
difference. On the quiet mesh the contributions to core MAE from
the nearest and next pairs dropped by 0.0599 and 0.0558 points,
but the remaining cells added 0.4209 points. On the original mesh
the corresponding changes were −0.0292, −0.1040 and +0.3130 points.
Each contribution divides by the full core volume of its run.
The remainder includes changes in which cells occupy the window.

This also puts the quiet start's gain under normal sharing in
perspective. The tracked labels make up about 16% of core volume.
Their combined contribution fell by 0.153 points, while the
remaining cells accounted for another 0.174 points. Following
only the nearest cells would miss over half the improvement.

## Checks and next test

All seven controls and 32 profiles completed on REANA. All 8,192
label histories crossed, with no re-exits. The worst single-cell
logarithmic closure residual was 5.04 × 10⁻¹⁶ or less. The paired
residual stayed below 7.15 × 10⁻¹⁶. Six replay runs matched the
previous gas and field digests at input, switch and endpoint.
The [reproduction guide](REPRODUCE.md) includes the receipt,
conservation and independent divergence checks.

These three 8³ tile realizations are a small sample. Repetition
along x and reuse at different N give no extra independent tiles.
The transverse extent changes with N. No order of convergence or
strong-field qualification follows. Keep the earlier [undamped
failures](../README.md#six-archive-comparisons-failed) and
[strong-field limitation](../../DAMPING.md).

The next diagnostic should separate gas entropy advected across
faces from entropy generated inside cells during the first two
spacings. Include cells beyond the first two pairs. Compare the
result with the same initial gas in a zero-field collision using
its own exact jump. Keep the original and quiet moving meshes and
ordinary sharing. That would test how much of the early entropy
excess occurs even without a magnetic force.
