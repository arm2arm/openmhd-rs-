# Does partitioning change the gravitational work?

[Partition protocol](PROTOCOL.md) · [Aperture protocol](APERTURES.md) ·
[Replay](REPLAY.md) · [REANA records](evidence/receipts.json)

**1 January 2027.** All ordered cell records matched byte for byte
with one, three and eight MPICH processes on one node. Each layout
also reproduced the six sums and step factors of the earlier
[single-process replay](../README.md). Both checks start at
z = 1.5. Each box advances by one shared step with one gas substep.
The alternative density changes only the diagnostic work calculation.
The evolving state still uses the default work.

| Gas cells | Records per layout | 1 process (s) | 3 processes (s) | 8 processes (s) |
|---|---:|---:|---:|---:|
| [32³](evidence/case-32.json) | 32,768 | 13.01 | 4.96 | 2.27 |
| [64³](evidence/case-64.json) | 262,144 | 110.05 | 40.83 | 16.60 |

These single timings include launch, checkpoint loading, a production
step, diagnostic replays and writing the records. They do not measure
multi-node scaling or the cost of the production solver alone.

## Work inside eight matched haloes

At each opening radius, divide the sum of absolute work differences
by the sum of absolute default work or by the opening gas thermal
energy. Take the median across populated spheres. The last column
gives the largest individual cell difference divided by that cell's
opening heat. Distances are physical kpc/h around fixed common-ID
centres. The linked records also contain signed changes, totals
and each individual sphere.

| Grid | Radius | Populated | Change / work (ppm) | Change / heat (ppm) | Peak cell / heat (ppm) |
|---|---:|---:|---:|---:|---:|
| [32³](evidence/profile-32.json) | 50 | 3/8 | 7.700 | 0.2299 | 2.989 |
| | 100 | 8/8 | 6.525 | 0.2306 | 4.740 |
| | 200 | 8/8 | 5.842 | 0.2446 | 4.740 |
| | 400 | 8/8 | 5.691 | 0.2465 | 4.740 |
| | 800 | 8/8 | 5.453 | 0.2279 | 45.27 |
| [64³](evidence/profile-64.json) | 50 | 8/8 | 5.156 | 0.04925 | 0.5669 |
| | 100 | 8/8 | 4.624 | 0.02696 | 0.8224 |
| | 200 | 8/8 | 4.011 | 0.01945 | 0.8224 |
| | 400 | 8/8 | 3.602 | 0.01415 | 3.288 |
| | 800 | 8/8 | 3.229 | 0.01347 | 14.78 |

The largest cell differences in the full boxes reached **1.0204%**
and **0.1697%** of their opening heat. Neither extreme occurred inside
these 800 kpc/h spheres. Small volume averages can hide local changes.

For default work W and closing deferred work D, the ratio
Σ|W| / (Σ|W| + Σ|D − W|) had a median of 1 at 200 kpc/h on both
grids. At 800 kpc/h the medians were 0.303 and 0.660. The separate
whole-box ratios were 0.101 and 0.090. The residual includes advection
and thermal bookkeeping. This ratio describes their relative
magnitudes and cannot identify the cause of the residual.

The change at 200 kpc/h remains small even where the current step
dominates the deferred work. The two grids use different step
lengths. These measurements establish neither an order of convergence
nor the cumulative effect on the enclosed gas excess. C2 stays open.

## How much gas did the extremes affect?

The [follow-up](TAIL.md) found **one cell on each grid** above
0.1% of its opening heat. The largest relative changes occurred
where the heat denominator was small. The two peak cells together
with their respective box measurements are shown below.

| Grid | Cells at or above 0.01% | Share of gas mass | Peak cell index | Nearest selected centre (physical Mpc/h) | Peak / closing heat |
|---|---:|---:|---:|---:|---:|
| [32³](evidence/tail-32.json) | 13 | 0.02587% | 19,685 | 6.125 | 0.9618% |
| [64³](evidence/tail-64.json) | 8 | 0.001552% | 119,711 | 5.685 | 0.1543% |

None of those 21 cells lay within 800 physical kpc/h of the eight
centres in its own box. All cells retained positive thermal energy.
Adding the signed deferred balance to that energy gave a nonpositive
sum in 13,799 and 88,634 cells respectively. Substituting the
alternative work changed no signs. The solver carries this balance
separately. Treating the whole balance as heat immediately would
violate positivity in those cells. The next fluxes and entropy
decision are outside this measurement.
