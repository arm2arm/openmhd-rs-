# Can the crossing clock continue across a particle snapshot?

30 December 2026 UTC, for #66. Fixed at the start of this work,
after [the two-interval comparison](../crossing-clock/RESULTS.md)
at d2ae94b28, before any new implementation or execution.

Add explicitly requested, versioned clock state for the direct
Gaussian-split option. Keep the ordinary particle CSV, force law,
thresholds and defaults unchanged. Bind the state to the exact
synchronized particles and IDs, acceleration, epoch, cosmology, mesh,
assignment, split and softening, PM log cap, η and maximum bin.
Reject missing, corrupted or mismatched state. Failure must not
partially replace the synchronized clock.

Run independent controls concurrently as individual REANA workflows
with one CPU, one thread and 2 GiB. Exercise a round trip, identity,
settings, integrity, a rejected restore, ordinary behaviour and
explicit CLI selection. Require all to pass before integration.

Use both original 64³ coarse inputs at a = 0.3535533905932738 and
0.5946035575013605 in a 100 comoving Mpc/h periodic cube. Keep the
512³ direct Gaussian TSC, 0.02 comoving Mpc/h softening, background,
binary64, η = 0.00125 and maximum bin 12. Advance for four consecutive
PM intervals with cap 0.00125 in ln a. Keep the first two boundaries
from the prior two-step comparison. Extend twice by exp(ln a + cap).
Request each output, the same 19 sparse IDs and the optional sidecars.

Run the two continuous controls concurrently. Require native midpoint
and second snapshot hashes to reproduce the earlier records, first
two bin logs, sparse traces and delay masks to agree, preserved IDs
and masses, and normalized net momentum drift below 10⁻¹⁰. Require
all boundaries beyond the initial one to have comparable opening
history. Stop if a prerequisite fails.

Use the first output CSV and matching clock sidecar to restart each
case in a new process. Verify the input CSV and sidecar hashes before
starting. Run the independent remaining three-step jobs concurrently,
one workflow each. Require byte-identical native particle snapshots,
including every position, peculiar velocity and canonical momentum,
and byte-identical sidecars. Require equality of every work, bin,
sparse state, impulse and retained-mask record after rebasing only
step and output ordinals and omitting preparation timing. Record
every cost and failure. Request eight CPUs, eight Rayon workers,
one BLAS and OpenMP thread, 20 GiB and a 900-second solver timeout
per integration. No long trajectory or new acceptance follows.
The original 23/24 halo comparison and 144/144 power results stand.
