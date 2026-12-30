# The reciprocal tree keeps the same 25 particles on the finer clock

30 December 2026 UTC · [Issue #66](https://github.com/arm2arm/openmhd-rs-/issues/66)

**The opt-in delay reproduces the direct decision for all 25 held
particles at θ = 0, 0.15 and 0.30.** At θ = 0.30 it brings every one
of the 19 selected pairs closer to the finer reference in both position
and canonical momentum. The gain in momentum RMS across the full
cube is 0.495%. The tree took longer than the direct short force in
this window.

These are two PM intervals starting from the same
[coarse snapshot](../crossing-restart/RESULTS.md) at a = 0.5946035575013605.
The separate [long comparison](../RESULTS.md) still passes 144/144
power comparisons and 23/24 halo counts. Its 256–511 count remains
35 versus 42. There is no new qualification or default change.

## What changes in the solver?

The [crossing option](REPLAY.md) now supports reciprocal TreePM.
The rule compares periodic pair distances at two consecutive openings
with the same PM width, η and bin limit. When a pair crosses ε in
either direction as its proposed clock slows, retain the previous
fastest member's bin for one PM interval, both if tied. The next
comparison uses ordinary proposals. A hold cannot prolong itself.

The [geometry lookup](../../../../../../crates/cosmology/src/block/crossing.rs)
uses exact particle positions. The
[tree walk](../../../../../../crates/cosmology/src/split/tree.rs)
opens groups with mixed pair clocks and every interaction whose
distance range intersects the 2.8ε spline support. The tree
continues to supply the short force, including reciprocal kicks on
both sides of a pair. This implementation uses a single process.

We kept the [registered](PROTOCOL.md) 100 comoving Mpc/h periodic
cube, 64³ collisionless particles, 512³ Gaussian TSC mesh,
ε = 0.02 comoving Mpc/h and four virtual lanes per tree. Both PM
intervals span 0.00125 in ln a with η = 0.00125 and maximum bin 12.
We compared the same two PM times against the earlier direct
[η/64 run](../midpoint/RESULTS.md). That run shares the PM error and
particle realization. It measures sensitivity to the short-range clock.

## What happens at the close pairs?

All four delayed cases counted 18 inward and five outward crossings
that triggered a hold, retaining 25 particles at bin 3 instead of
bin 2. This includes [neighbour 246758](../midpoint/RESULTS.md).
The [preselected sample](../approaches/selection.json) contains 14
inward and five outward disjoint pairs. The table shows RMS vector
differences from direct η/64 at a = 0.5960919260806461. Position is
comoving in pc/h and specific canonical momentum q = a v is in km/s.

| θ = 0.30 | Ordinary x | Delayed x | Ordinary q | Delayed q |
| --- | ---: | ---: | ---: | ---: |
| 14 inward pairs | 4.1310 | 1.8003 | 0.081931 | 0.031011 |
| 5 outward pairs | 2.9017 | 1.9739 | 0.052844 | 0.027176 |
| All 262,144 particles | 0.61075 | 0.60891 | 0.00939394 | 0.00934745 |
| Previously traced 246757 | 4.1143 | 0.5862 | 0.026010 | 0.021151 |

The direct delay improved the same 19 pairs. The full-box momentum
residual for delayed θ = 0.30 is slightly larger than for delayed
direct, 0.00934745 versus 0.00934536 km/s. The [full scores](scores.tsv)
include the whole cube, each pair and the earlier sparse cohort. The
single-ID rows give context for the earlier link investigation.

## Accuracy and measured work

At θ = 0 the tree matched direct bin populations, per-bin pair counts
and masks. The largest of the two x RMS differences was 3.17 × 10⁻¹⁸
box lengths and relative peculiar velocity RMS reached 2.32 × 10⁻¹⁵.
Both are below the registered 10⁻¹⁰ comparison limits. At θ = 0.15
the endpoint relative velocity difference from the open tree was
1.11 × 10⁻⁸ and at θ = 0.30 it was 6.34 × 10⁻⁷. The corresponding
position RMS differences were 0.000102 and 0.005373 pc/h.

| Delayed run | Exact pair kicks | Group kicks | Pairs covered by groups | Setup for delay (ms) | Wall (s) | CPU (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct | 151,413,918 | 0 | 0 | 36.35 | 34.65 | 189.00 |
| θ = 0 | 151,413,918 | 0 | 0 | 60.13 | 53.25 | 172.14 |
| θ = 0.15 | 151,382,400 | 1,488 | 31,518 | 52.46 | 53.10 | 173.22 |
| θ = 0.30 | 151,145,594 | 8,188 | 264,252 | 50.38 | 53.84 | 173.45 |

These are scheduled half kicks including fused and cached contributions.
Only 0.175% of scheduled pairs were covered by groups at θ = 0.30.
The delay adds 60,114 scheduled pairs to both direct and θ = 0.30,
about 0.040%. Their ordinary wall times were 35.66 and 52.22 s.
[Timings](overview.tsv) include solver startup and native output.
Each case used eight CPU workers and one timing sample. Peak resident
memory was 4,419.4 MiB or less. This has no MPI scaling measurement.

## Restart checks

The [13 controls](controls.json) include periodic held pairs, mixed
clocks, grouped work, cache reconstruction, invalid data and force
settings with identical accelerations. Direct and tree checkpoints
have separate tags. The tree record binds the opening angle, multipole
order and configured lane count. Failed restores leave the previous
state intact. The direct records still match the earlier native data.

All [six histories](continuous.json) and [three restarts](resumed.json)
passed their prerequisites. Restarting from the first tree output
reproduced the final particle CSV and 6,553,720-byte companion exactly
at each angle. All [decisions](decisions.tsv), impulses, sparse
states and tree work agreed after rebasing ordinals and excluding
preparation times. Normalized momentum drift across all nine jobs
stayed below 4.04 × 10⁻¹⁸. The checks cover this binary and the
specified PM boundaries. See [replay instructions](REPLAY.md).

## Why does θ = 0.30 change three other clocks?

Population counts alone show a net shift of one particle between
bins 3 and 2. Comparing the complete second proposal vectors reveals
**three** changes. None of these particles was held. The first
proposals matched direct at every angle. The second proposals at
θ = 0 and 0.15 also matched direct for every particle.

After observing the three changes we [registered](FORCE_PROTOCOL.md)
a separate test. We evaluated both force models on both midpoint
catalogues, with identical mesh origin and no time evolution. All four
[static jobs](forces.json) used the same binary. Recomputing the
ordinary bins from the two matched acceleration catalogues recovered
both original vectors exactly.

**At fixed gravity, exchanging the two sets of positions changed zero
bins. At fixed positions, changing the force model moved exactly the
same three bins on both catalogues.** The table shows the signed margin
of the acceleration norm above the threshold for moving into the finer
bin, in parts per million. Both columns use direct midpoint positions.

| ID | Direct bin | θ = 0.30 bin | Direct margin | θ = 0.30 margin |
| ---: | ---: | ---: | ---: | ---: |
| 4416 | 2 | 1 | +25.25 | −79.28 |
| 31493 | 3 | 2 | +164.94 | −55.34 |
| 215643 | 1 | 2 | −271.58 | +34.58 |

![Three acceleration margins cross zero on identical positions](margins.svg)

For the coarser of the two bins b, the threshold is
2η ε a₀³ H(a₁)² / (Δ ln a / 2ᵇ)². Here a₀ and a₁ bound the second
interval. The [measured forces](forces.tsv) include both catalogues
and all three components. Changing the positions shifted these
margins by less than 0.001 ppm at fixed gravity.

This separates a force approximation effect from the close-pair rule
on these inputs. It does not show whether any of the three differences
persists for a longer history or changes the final halo catalogue.
A future comparison can track the margin to the next bin alongside
the hold list. Aggregate counts alone miss cancelling changes.
