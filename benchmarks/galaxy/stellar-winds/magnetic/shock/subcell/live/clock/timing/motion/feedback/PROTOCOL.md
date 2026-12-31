# Does moving-face quadrature survive feedback for one outer interval?

Freeze the [moving-face replay](../README.md) at `c375b3852`.
Use **only quiet tile 104729**, where moving whole regressed against
frozen whole. Retain the same gas-only N = 96 initial restart,
periodic domain, units, clock and production defaults. Run exactly
one ordinary outer interval with its own adaptive gas steps.
Measure the first gas endpoint and the last gas endpoint before the
final gravity kick. No two-spacing evolution or magnetic run.

## Controls before feedback

Require the archived replay, including all twelve projected screens.
On one new binary repeat the shared frame, oblique cut, translating
work and independent polygon controls. Run a fifth, sixth and seventh
control for native, unchanged Area and unchanged Margin through the
one interval. Check each against its archived initial restart, gas
step and tracked flux records through that endpoint and the first
cell snapshots. For both tracked controls, also reproduce the
first moving-face measurement and record its predicted split change
for each of the 512 labels. Check all conservation, positivity,
geometry, time and retry conditions below. Stop on any failure.

## Two live probes

Only after all controls, on separate branches of the same initial
state use the split rule with Area and Margin. At each gas step
visit all supported opening faces with a matching closing pair.
Use the [same selection, predicted intervals and local ALE contrast](../REPRODUCE.md#moving-face-calculation)
as the archived measurement. Add the same rate change to the opening
and closing fluxes of each selected pair before the solver applies
the two half weights, checks positivity and records mass transport.
Each shared row enters the adjacent cells with opposite signs.
Keep native volume sweep, donor, clock and subsequent mesh motion.
Require zero tracers in this isolated fixture. No benchmark label,
known shock location or jump may enter the correction.

Require positive density and pressure throughout, no retries or
floor additions, zero tracer transport, and the previous 10⁻¹⁰
bounds on geometry, patch partition, reversal, gas budgets and
conservation of mass, momentum and energy including owed energy.
Report the separate sweep residual. Require equal starting digests,
first times and first cell geometry. Check first-step changes to
mass, momentum and total energy against the unchanged observer on
every measured label to 10⁻¹⁰ in h³ units. Require activity and
at least one following gas step. Require common outer time.
Record and stop on failure, with no follow-on run.

Compare both live probes with native and their own unchanged tracked
controls on the nearest 128 labels and the other 384. Compute signed
and mean absolute density, pressure and log entropy errors against
the exact conservative averages on each current cell. Report every
increase. Apply the previous 20% central log entropy reduction
and 0.005 maximum other-label increase as descriptive checks at both
endpoints, retaining failures. The two-spacing decision stays open.

Each independent job gets its own REANA workflow with four CPUs,
4 GiB, four Rayon workers, one Rust harness thread and one thread
each for OpenMP and BLAS. Submit each ready set concurrently.
