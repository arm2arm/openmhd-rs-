# Does the close-encounter delay work with the reciprocal tree?

30 December 2026 UTC, for #66. Defined after the [direct repeat
tests](../repeated-crossings/RESULTS.md) at 75810d86c, before any
new implementation, build or execution.

Use the same endpoint geometry, pair rule and unmodified bin proposals
as [the direct clock](../crossing-clock/PROTOCOL.md). The tree already
requires one pair bin per accepted group and opens every interaction
whose separation range intersects the spline support at 2.8ε. Find
crossings exactly, never via node centroids. Keep the reciprocal tree
for the short-range force, including mixed clocks. Do not select any
time bins by ID. Keep direct checkpoint bytes and existing defaults.

Use an explicit tree clock checkpoint version. Bind the assignment,
split, softening, cutoff, opening angle, multipole order, configured
virtual tree lanes, cosmology, epoch, sorted full particle state,
total force, η, bin limit and PM cap. Reject direct/tree cross-loads,
changed settings and invalid bytes before replacing any cache.
Require deterministic restart on the same solver and settings.
Do not infer MPI support from this single-process test.

## Prerequisites

Build the locked x86-64 Linux release. Require formatting and strict
cosmology Clippy, plus independent REANA unit controls for direct
behaviour, exact and grouped tree work, mixed bins, periodic encounters,
force identity, corruption, cache behaviour, restart and the CLI.
One CPU and thread, 2 GiB and 240 seconds per control. Stop on failure.

## Short matched window

Use the later coarse input s2 from the [four-interval history](../crossing-restart/PROTOCOL.md).
This includes the previously identified neighbour and 23 direct pair
crossings during the first interval. It uses 64³ collisionless particles
and the 512³ Gaussian TSC mesh in a 100 comoving Mpc/h periodic cube.
Keep the Gaussian width 1.5 cells, cutoff eight widths, ε = 0.02 comoving
Mpc/h, flat ΛCDM, Ωₘ = 0.308, H₀ = 100 and G = 43.0187083681447.
Use binary64. Mass is in 10¹⁰ solar masses/h, q = a v and v in km/s.
Start at a = 0.5946035575013605. Save at 0.5953472766758828 and
0.5960919260806461. Keep the cap 0.00125 in ln a, η = 0.00125,
maximum bin 12 and 19 historical sparse traces.

After controls pass run six independent windows concurrently on REANA.
Use ordinary direct, delayed direct, delayed open tree θ = 0, delayed
θ = 0.15, delayed θ = 0.30 and ordinary θ = 0.30. Use the reciprocal
quadrupole tree with four ordered virtual lanes in all tree cases.
Request eight CPUs, eight Rayon workers, one OpenMP and BLAS thread,
20 GiB and a 900-second solver timeout per case. Require the exact
native input digest, finite periodic particles, the expected epochs,
unchanged sorted IDs and masses, mixed bins, sparse impulse closure
and normalized canonical momentum drift below 10⁻¹⁰. Require all
ordinary and delayed direct outputs to match earlier native snapshots,
clock and sparse records, delay masks and the delayed sidecar digests.
Exclude only preparation timing and account for the extra midpoint
output in the ordinary snapshot index.

For every delayed tree case count scheduled exact pair and accepted
group half kicks separately, including fused or cached contributions.
Do not infer acceptance from the covered-pair count. At θ = 0 require
zero groups, direct bin populations, pair counts and masks, periodic
position RMS below 10⁻¹⁰ box lengths and relative peculiar velocity
RMS below 10⁻¹⁰ versus delayed direct at both outputs, following the
[opened-tree check](../../../TREE.md). The tree caches its opening PM
field at construction and reports one PM evaluation per step. Require
each finite-angle run to report whether it used groups. A case with
zero groups cannot establish the effect of approximation.

After the above checks pass, restart each of the three delayed trees
from its own first particle output and matching sidecar. Transfer
each pair losslessly and verify both digests. Run all three remaining
one-step windows concurrently, one REANA workflow each at the same
resources. Require byte-identical native particle and clock files
versus the continuous partner and identical masks, work, bins, sparse
states and impulses. Rebase only step and snapshot ordinals. Omit
preparation times from identity comparisons.

## Reductions and scope

Measure minimum-image x RMS and maximum, relative peculiar velocity
RMS and q RMS versus delayed direct, and the same residuals versus
the previously verified direct η/64 reference at the same PM times.
Compare all particles and the previously fixed s2 inward and outward
samples. Compare each delayed tree to the open tree. Measure how
delaying the clock at θ = 0.30 changes the residuals relative to the
ordinary tree. Record mask changes, retained bins, exact and grouped
work, timed preparation, solver wall and CPU time and peak resident
memory. These single jobs cannot establish speedup. Report any
reversals or deterioration. No finite-angle limit or acceptance is
introduced. Preserve 144/144 power comparisons and the separate
23/24 halo failure, 35 versus 42. Do not launch a long history.
