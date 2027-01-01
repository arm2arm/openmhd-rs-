# How the wind energy budget changes the star formation threshold

**With the production wind reservation, the choice of pressure match
dominated the local star formation response.** In the standard 64³
synthetic UV endpoint, the smooth source formed 71.27 million solar
masses in 1 Myr with its fixed threshold. Matching the ordinary
10⁴ K gas reduced that to 17.73 million solar masses, a **75.1%**
drop. Switching from zero to synthetic UV on those same cells while
holding the threshold fixed reduced formation by only **0.054%**.

These are responses of copies of measured gas at a = 0.205. Gas
volumes stayed fixed. No new star particles were drawn. There was
no subsequent gravitational evolution, wind launch or expansion.
The test did not change the production threshold.

[Protocol](PROTOCOL.md) · [Summary](evidence/summary.json) ·
[Cell contributions](evidence/attribution.json) ·
[REANA records](evidence/receipts.json) · [Replay](REPLAY.md)

## Why the threshold is different here

The [earlier pressure scan](../README.md) uses the full supernova
energy in the thermal closure. The evolving gas reserves 25% of that
energy for winds. In the threshold calculation this changes the
supernova temperature parameter from 100 to 75 million K. Using the
earlier 0.130286 H cm⁻³ calibration in a count of the box's eligible
gas would miss its actual selection rule. The checkpoint stores
1.080066913 × 10⁻²² kg/m³, or **0.0490757 H cm⁻³**.

| Ordinary gas target | Zero UV threshold (H cm⁻³) | Synthetic UV threshold (H cm⁻³) |
|---|---:|---:|
| Fixed ionized calibration at z = 0 with zero UV | 0.049076 | 0.049076 |
| Ionized reference energy at the current epoch | 0.049039 | 0.064852 |
| Network ionization at 10⁴ K at the current epoch | 0.253821 | 0.088115 |

At the fixed density the synthetic UV effective pressure exceeds the
ionized reference by 14.69% and the network target by 28.01%.
Recomputing the density removes the jump against the selected target.
That leaves a choice of physical calibration. The network target fixes
a temperature. It does not impose thermal balance.

## Eligibility and actual response

Each row below applies the synthetic field to the **same**
[standard gas state](evidence/public.json). Masses are gross formation
before immediate return, in millions of solar masses. The last column
uses the [tighter-clock gas state](evidence/fine.json) with the same
source treatment. Both measurements use eight equal calls over 1 Myr.

| Rule | Above threshold, standard | Forming, standard | Mass, standard | Above threshold, tighter clock | Mass, tighter clock |
|---|---:|---:|---:|---:|---:|
| Fixed | 14 | 2 | 71.27 | 14 | 64.95 |
| Ionized | 5 | 2 | 61.95 | 6 | 56.40 |
| Network at 10⁴ K | 1 | 1 | 17.73 | 0 | 0 |

An [exploratory attribution](attribution.py) explains the drop in
the standard state. Only two gas rows carried clouds.

| Row | Hydrogen density (cm⁻³) | Fixed mass | Network mass | Network phase at opening |
|---|---:|---:|---:|---|
| 23,997 | 0.089362 | 23.85 | 17.73 | Condensing |
| 110,448 | 0.082336 | 47.42 | 0 | Clouds dissolve |

Row 110,448 accounts for 88.6% of the reduction. In the tighter-clock
state both cloud-bearing rows lie below the network threshold. Its
densest cloud-bearing row reaches only 0.087343 H cm⁻³. This explains
the zero in the last column. A comparison of the two states alone
cannot attribute their different gas inventories to UV, since changing
the original step sequence also changed the dynamics and draws.

The [zero-UV history](evidence/zero.json) also had two forming cells
under the fixed prescription. Using zero radiation and its network
target left no cells above threshold on any of the five snapshots.
At [32³](evidence/low-direct.json) the candidate set was empty for all
treatments. This is a count of unresolved dense gas in a particular
box. It gives no estimate of the efficiency of a resolved galaxy.

## What passed

All 30 snapshot and treatment combinations passed the registered
checks. The [changed-rank restart](evidence/resume.json) reproduced
the standard selected cells, regimes, transfers and subdivisions
exactly. These two endpoints count as one physical history. The largest
four-to-eight call change in gross formation was 0.175% or less.
Every mass, metal and energy residual was below 6 × 10⁻¹⁶ on the
registered normalization. The duplicate gas snapshot and the empty
32³ sample are included in the 30 comparisons.

The [previous failed thermal scans](../README.md#where-the-thermal-comparison-failed)
remain failed. Two forming cells, a synthetic background and a single
epoch cannot qualify a new threshold for a live cosmological run.
Keep the existing calibration and report its pressure mismatch.
[Issue #546](https://github.com/arm2arm/openmhd-rs-/issues/546) remains open.
