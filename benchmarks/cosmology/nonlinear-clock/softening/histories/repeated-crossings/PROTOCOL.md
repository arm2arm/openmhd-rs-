# Does an applied delay propagate through a restored opening?

30 December 2026 UTC, for #66. Defined after [the restart
study](../crossing-restart/RESULTS.md) at d39338521, before execution.
The earlier tests of a single delay and a failed restore do not
combine consecutive crossings on the same particle. No particle was
held twice in either four-step replay.

Exercise the actual direct clock and checkpoint codec on three tiny
deterministic fixtures. Use binary64 and dimensionless comoving units,
a periodic unit cube, 32³ Gaussian-split TSC, ε = 0.01, H₀ = G = 1,
Ωₘ = 0.3, a₀ = 1, three PM steps of width 0.0001 in ln a,
η = 0.000001625 and maximum bin 12. Set masses as fractions of the
background mass. Set the initial coordinates and momenta to make the
crossings. Do not prescribe any bins, forces or later states.

* An equal-mass pair initially 0.0105 apart passes through and separates.
  Require the two ordinary proposals 3 → 2 → 2. On entering, both
  keep bin 3. On leaving, both must use bin 2.
* Three particles have fractions 0.02, 0.76, 0.22. The first particle
  separates from the second and approaches the third. Require proposals
  3 → 2 → 1. Its two valid delays must give bins 3 and then 2.
* Exchange the two heavier masses and start the arriving particle
  farther away with higher speed. Require proposals 2 → 1 → 3.
  The final refinement must take effect at once.

For every fixture save after the first actual delay. Inspect the wire
record and require the previous ordinary proposal. Restore on a new
system, then attempt a rejected restore there. Require the previous
valid checkpoint to remain byte-identical. Compare the next actual
step with the uninterrupted solver in all work counters, traces,
held IDs, states, forces and subsequent checkpoint bytes. Require
each crossing to occur in its stated direction. Record any miss.
These are tests of the clock and serialization. They do not measure
the physical accuracy of rapid particle encounters.

Run each new test as its own concurrent REANA workflow with one CPU,
one thread, 2 GiB and a 240-second limit after compilation. Change no
production code, defaults or thresholds. No long runs. The registered
23/24 halo failure and 144/144 power comparisons stand.
