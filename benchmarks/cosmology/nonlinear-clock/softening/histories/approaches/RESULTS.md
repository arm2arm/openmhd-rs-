# Delaying a clock slowdown helps all 28 disjoint close pairs

30 December 2026 UTC · [Issue #66](https://github.com/arm2arm/openmhd-rs-/issues/66)

**The effect extends beyond the [original neighbour](../midpoint/RESULTS.md).**
Delaying a proposed slowdown at an inward crossing reduced the
position and momentum differences from a finer reference on all
20 selected approaches. The outward control also reduced both
differences on all eight selected departures. Across the full
262,144-particle cube the largest reduction was 0.447% in momentum
RMS. These are short, fixed-input experiments. The
[original time comparison](../RESULTS.md) still passes 144/144 power
comparisons and fails one of 24 halo counts, 35 versus 42 in the
256–511 bin. No production default, solver or tolerance changed.

## What changes in the clock?

Start at each of two archived epochs. Advance twice by Δ ln a = 0.00125.
At the midpoint the ordinary solver reassigns individual time bins
from acceleration. A pair takes the faster of its two clocks. If the
proposed pair clock slows and the separation crosses ε = 20 comoving
kpc/h, retain the previous bin of the previously fastest member
for one PM interval. Keep both bins if tied. Never block a refinement.
Apply the retained bin on all interactions of that particle, with
reciprocal kicks. Test inward and outward crossings **in separate
runs** on the same first-half state. The rule uses no particle IDs.

The [scope](PROTOCOL.md) was fixed at `b4bdfbbfc`. Both ordinary
replays reproduced their archived native files and sparse traces.
The Rust neighbour traversal and a separate Python bucket search
agreed on all 33 qualifying pairs and all applied bin choices.
The [selection](selection.json) was committed at `74db6043d` before
the conditional runs. We excluded the discovery pair and four pairs
near another selected encounter. The retained pairs share no IDs.
At each epoch the distance from either participant to any other
retained pair exceeds twice the direct-force cutoff. They still
share a cosmological realization and its long-range forces.

## What happens at a crossing?

Compare the endpoint to a reference with η reduced from 0.00125
by a factor of 64 at identical PM times. Position x is periodic and
comoving. Specific canonical momentum is q = a v. Values below are
RMS norms of vector differences over the two members of each pair,
then over the stated sample.

| Selected pairs | Clock | x (pc/h) | q (km/s) |
| --- | --- | ---: | ---: |
| 20 inward | Ordinary | 4.542 | 0.07325 |
| 20 inward | Delay inward | 1.797 | 0.02813 |
| 20 inward | Delay outward | 4.542 | 0.07325 |
| 20 inward | Ordinary η/16 | 0.216 | 0.00347 |
| 8 outward | Ordinary | 3.152 | 0.04993 |
| 8 outward | Delay inward | 3.152 | 0.04993 |
| 8 outward | Delay outward | 2.159 | 0.02773 |
| 8 outward | Ordinary η/16 | 0.150 | 0.00238 |

On the inward sample the corresponding delay reduces x and q RMS
by **60.4% and 61.6%**. On the outward sample the reductions are
**31.5% and 44.5%**. No pair worsened on either measure under its
own direction's delay. Effects vary substantially. On IDs 110645
and 118774 at a = 0.354 the inward delay lowers q RMS by less than
1%. The opposite-direction control barely changes aggregate results.
It increases q differences on four inward and two outward pairs.
The [table](scores.tsv) gives each pair in each case.

![Ratios to ordinary integration for the two separate crossing rules](approaches.svg)

## Whole cube and work

Each epoch starts from the same material for all its cases. Ratios
below compare with the ordinary clock on all 64³ particles. Extra
work counts scheduled reciprocal pair kicks over both PM intervals,
including each half kick in a fused update.

| Start | Delay | Bins retained | x ratio | q ratio | Extra kicks | Extra kicks (%) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 0.354 | Inward | 9 | 0.99710 | 0.99731 | 9,914 | 0.0270 |
| 0.354 | Outward | 5 | 0.99942 | 0.99864 | 11,316 | 0.0308 |
| 0.595 | Inward | 20 | 0.99724 | 0.99553 | 50,030 | 0.0331 |
| 0.595 | Outward | 5 | 0.99973 | 0.99952 | 10,084 | 0.00666 |

The original runs used 36,732,908 and 151,353,804 scheduled pair
kicks. The kick counts omit the cost of finding crossings. They do
not measure throughput. Ordinary η/16 requires 3.79 and 3.97 times
the ordinary work and reduces both whole-box differences to about
4.75% of the base values. The finer solution still shares the PM
approximation, force model and finite particle realization.

The outgoing result limits a purely infall explanation. An experiment
that defers coarsening in both directions together is warranted. It
would need to measure the cost of finding pairs and check the same
short histories before any longer evolution. These experiments do
not establish which encounters affected the final halo count.

All [six controls](controls.json), [two ordinary replays](baselines.json)
and [six further cases](interventions.json) verified on REANA. The
later η/16 and η/64 endpoints were recovered from earlier workflows
and authenticated by their original hashes. The maximum normalized
total momentum drift over these cases and references was below
7.52 × 10⁻¹⁸. The [archive](summary.json.gz) and
[reproduction instructions](REPLAY.md) include all results.
