# Common short-range hierarchy for dark matter, live stars and a central sink

Registered 30 December 2026 after `b8497de68`. This experiment extends the
[dark-only correction](../dark-blocks/README.md) to all collisionless
pairs. It keeps the old clock and the ordinary shared step as controls.
Keep the same outer step limit. The question is whether all three species
can share adaptive substeps without double kicks, premature births or
duplicate contributions from the replicated central orbit. This does
not measure performance or certify C1, C2 or C3.

## Method and controls

Use binary64. In comoving coordinates x, momentum per mass u = a v_pec,
kick by the integral of da/(a² H) and drift by the integral of da/(a³ H).
Determine b from the initial TreePM force of the collisionless particles,
using the existing dyadic [bin rule](../../../crates/cosmology/src/block.rs).
For a short pair use max(b1, b2), subtracting its two outer short kick
weights before the force sums. All particle pairs including star–dark,
star–star, sink–dark and sink–star participate. No gas mass, PM force
or gas interaction is subcycled here. Keep the Courant gas update.
Only at the synchronized boundary apply the thermal G3 source, stochastic
births and optional K08 gas transfers. Use the complete joint gravity
at both boundaries, including after a mass change. A new birth or seed
first enters a block on the following interval.

1. With an unclustered dense 4³ gas + 4³ dark control, verify the
   one-bin limit against the shared step including new stars, K08 and
   subsequent heating. Verify rollback on an invalid bin cap and on
   disagreement between ranks on the type of clock. Include a layout
   with empty gas owners. Check that the selected next clock cannot be
   exchanged for a dark-only clock at restart, even with identical
   numerical settings, and re-read on another rank count.
2. Independently sum every short pair for a small periodic box with
   moving dark matter, stars and one sink. Use θ = 0, TSC, the existing
   Gaussian length 1.5 mesh spacings, cutoff 6 times this length and
   spline radius 2.8 ε. Compute the schedule from a separate serial
   force evaluation, apply both half-kicks on each pair's own interval
   and drift on the common finest grid. Require occupied distinct bins,
   actual short interactions of all three species, agreement of
   populations, and absolute discrepancies below 10⁻¹¹ of the box
   width in position and 10⁻¹¹ of max(1, maximum absolute input or
   output u) in velocity. Check reciprocal momentum of the correction
   relative to the sum of absolute momenta at the same tolerance.
3. Retain the previous dark, stellar, sink, collective and checkpoint
   regressions. Use separate concurrent REANA workflows, one test per
   case, one CPU, 3 GiB and one worker per library. Only after the
   preflights succeed, run the MPI comparisons below.

## MPI trajectories

Repeat the [active K08 fixture](../active-k08-clocks/PROTOCOL.md)
in the same periodic 50 comoving Mpc/h box with 16³ gas cells, 16³ dark
particles, zero UV, γ = 5/3, a 32³ force mesh and θ = 0.3. Use exactly
its initial conditions and settings. The epochs are a = 0.01,
0.0101, 0.010101 and 0.010102. Compare the undivided and four-rank
trajectories. Use η = 1 with maximum bin zero for the shared-step
limit, then η = 2.5 × 10⁻⁵ for the first interval and 2.5 × 10⁻⁹
for the next two, with maximum depth 8, for mixed steps. Compare
with the prior dark-only solution. Report changes, including in the
selected seed, without requiring equality for different clocks.
Changing layout must reproduce ID-ordered gas, dark, stellar, birth
and force fingerprints, the sink orbit, activation and the bin
histories. Require the total particle count to equal the **opening**
count, including the sink just once. Require multiple bins, active
pair kicks, stellar and sink participation and a measurable change
in existing stellar trajectories. Report whether the sink is in a
fine bin and compare its motion separately.

Reproduce the registered [source, energy and momentum limits](../active-k08-clocks/PROTOCOL.md)
of 10⁻¹¹, including normalized differences of the signed binding
transfer, positivity and the 0.005 ΔM c² thermal feedback rule. Recheck
the existing shared and dark-only solutions. Exercise rank-changing
restart through the public source driver with an independent comparison
of the physical records. Each job uses one CPU per MPI rank, 8 GiB,
single-threaded libraries and a separate REANA workflow. Stage
independent cases concurrently, and require a verified write before
dispatching its readers. Keep failed checks and the original limits.

### Public driver inputs fixed before MPI dispatch

Use the [dense driver fixture](../source-driver-mpi/PROTOCOL.md) with
16³ cells and 16³ unperturbed dark particles, the same source and sink
settings, and the same final endpoints 0.0101 and 0.010101. Request the
joint clock throughout with η = 6 × 10⁻¹⁴ and maximum bin 8. This
symmetric initial state differs from the displaced active fixture above.
Compare a direct three-rank history to a two-rank checkpoint continued
on three ranks. Require equal per-ID physical records, births, sink
history and clock decisions, with the same source tolerances. Request
the dark-only clock at the same η and depth on a second three-rank
reader and require rejection with unchanged files.

### Paired refinement follow-up

The short active run at c4876f9ef gave changes of order 10⁻¹⁴ comoving
Mpc/h in existing stellar positions. Those changes alone cannot separate
the effect of subcycling from rounding. Before running a follow-up,
extend the independent six-body test to a = 0.25025 from 0.25, keeping
the opening configuration, mass, softening, PM field, gas field and
outer integration fixed. Compare positions and canonical momentum per
mass immediately before the common closing kick. There are no gas
steps, new sources or new potential evaluations of the outer field
in this isolated test of the particle drift.

Use η = 1 for the one-bin control. For the other three production
drifts start with η = 0.00032 and quarter it twice to halve every
occupied interval. Require 8, 16 and 32 finest intervals. Compare
against direct pair schedules with 512 and 1,024 equal intervals.
Measure the maximum absolute periodic position and velocity component
errors, overall and by species. For each of the two overall errors,
require both successive refinement ratios to exceed 3, the finest
error to be below the one-bin error, and the difference between
the two direct references to be below 1% of the finest error. Require
stellar and sink positions to move relative to the one-bin result by
more than 10⁻¹¹ of the width. These limits apply only to this one
manufactured drift. Keep each of the six cases in its own one-CPU,
3 GiB REANA job and recheck the original control.
