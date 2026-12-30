# The combined local clock improves all 28 test pairs and shifts the box RMS by less than 0.5%

30 December 2026 UTC · [Issue #66](https://github.com/arm2arm/openmhd-rs-/issues/66)

**The opt-in clock preserves the gains of both [separate crossing
tests](../approaches/RESULTS.md).** It uses no particle IDs to choose
bins. In two short replays the extra scheduled pair kicks were 0.058%
and 0.040%. The effect is concentrated on a few dozen particles.
The [original halo comparison](../RESULTS.md) still fails one count,
35 versus 42 in the 256–511 bin. Power passes 144/144 and halo
counts pass 23/24. No threshold or default changed.

![Reduction in differences from the finer integration on close pairs and all particles](effect.svg)

## What changes in the solver?

Use the new [direct Gaussian-split block option](REPLAY.md) with
`--delay-crossings`. At consecutive equal-width PM intervals a pair
can slow when its two particle bins change. If it also crosses the
softening radius, either inward or outward, keep the old bin of the
previously fastest member for one interval. Keep both when tied.
This applies to all interactions of each held particle. Refinements
are never suppressed. Store the ordinary proposals to avoid propagating
an inherited delay. A restart from particle data begins without history.

The [protocol](PROTOCOL.md) was fixed at `1ed53cd73` before implementation.
Use the same 64³ collisionless particles, 100 comoving Mpc/h periodic
cube, 512³ Gaussian TSC mesh, 0.02 comoving Mpc/h softening, η = 0.00125,
maximum bin 12 and two intervals of 0.00125 in ln a. The starting states
are coarse snapshots at a = 0.3535533905932738 and 0.5946035575013605.
Use binary64. Compare against identical PM times with η divided by 64.
This measures sensitivity to the short-range clock. Both solutions
share the PM approximation and particle realization.

## What improves?

For each case compute the RMS norm of the periodic position difference
x and specific canonical momentum difference q = a v against the finer
solution. The [28 pairs](../approaches/selection.json) share no IDs.
At a given epoch their direct-force neighbourhoods are separated.
These are the same pairs as in the one-direction experiments, so this
tests the combined implementation on known encounters.

| Sample | Ordinary x (pc/h) | Combined x (pc/h) | Ordinary q (km/s) | Combined q (km/s) |
| --- | ---: | ---: | ---: | ---: |
| 20 inward pairs | 4.5417 | 1.7970 | 0.073247 | 0.028135 |
| 8 outward pairs | 3.1523 | 2.1587 | 0.049927 | 0.027729 |
| All particles at first start | 0.45539 | 0.45381 | 0.0039678 | 0.0039517 |
| All particles at second start | 0.61073 | 0.60888 | 0.0093919 | 0.0093454 |

Both measures improve for every selected pair. In the full cube the
combined rule is slightly closer to the reference than either one-way
rule on both measures at both epochs. Ordinary η/16 is much closer,
at about 4.75% of the ordinary residual with 3.79 and 3.97 times as
many scheduled pair kicks. The [table](scores.tsv) includes all five
comparators for each pair.

**Individual changes are mixed.** The q residual increases for
110,968 and 108,851 particles, counting even the smallest change.
The median absolute change in that norm is only 3.66 × 10⁻¹⁵ and
9.10 × 10⁻¹⁵ km/s. The largest increases are 0.00555 km/s on ID
118774 and 0.00888 km/s on ID 63314. For example, the first of
these particles belongs to pair 110645–118774, whose q RMS improves
by just 0.80%. The maximum decreases are 0.0756 and 0.143 km/s.

After inspecting the main results we split the total decrease in
sum of squared residuals by membership in **any** qualifying pair.
The 20 and 46 participants respectively account for 95.2% and
90.9% of the q decrease and 94.1% and 93.5% of the x decrease.
This exploratory calculation includes the discovery pair and nearby
pairs excluded from the disjoint sample.

## Scheduled work and measured costs

The combined clock reproduces the exact union of the two independently
verified masks. At the first starting epoch six inward and four outward
crossings retain 14 particles in bin 3. At the second, 18 inward and
five outward crossings retain 25 in bin 3. All would have used bin 2.
Over both intervals the added scheduled reciprocal kicks are
21,214 and 60,114. The counters include each half kick in fused updates.

| Start | Clock | Scheduled kicks | Solver wall (s) | Solver CPU (s) | Peak RSS (MiB) |
| ---: | --- | ---: | ---: | ---: | ---: |
| 0.354 | Ordinary | 36,732,908 | 35.50 | 180.90 | 4,341 |
| 0.354 | Combined | 36,754,122 | 35.69 | 182.06 | 4,358 |
| 0.595 | Ordinary | 151,353,804 | 42.22 | 181.46 | 4,351 |
| 0.595 | Combined | 151,413,918 | 42.85 | 182.03 | 4,368 |

The first preparation took 13.1 and 13.7 ms, including construction
of the opening short-range index used by the integrator. The second
preparation took 11.2 and 22.8 ms, including both crossing searches
and recording all changes. The solver timing includes I/O and excludes
wrapper verification. CPU sums user and system time. Each case had
one REANA run requesting eight CPUs, eight Rayon workers and 20 GiB.
The recorded OpenMP-limited `nproc` was one and `cpu.max` was
`max 100000`. Separate workers and one sample per case prevent a
throughput conclusion.

All [eight controls](controls.json) passed before the [two ordinary
replays](baselines.json) reproduced all five native files and both
sparse logs at each epoch. Both [combined runs](interventions.json)
then matched the original first-interval sparse rows and bin work.
All four preserve IDs, masses and sparse impulse accounting. Maximum
normalized net momentum drift is below 4.04 × 10⁻¹⁸ in the new runs.
See the [archive and replay instructions](REPLAY.md).

These two-step checks exercise one decision per history. The
[subsequent restart study](../crossing-restart/RESULTS.md) tests
three consecutive decisions at each epoch with optional clock state.
No long trajectory, TreePM or MPI qualification follows from either
study. The original halo discrepancy remains unresolved.
