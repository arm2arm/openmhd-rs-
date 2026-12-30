# Counted TreePM with a single initial walk

30 December 2026 UTC, before execution. In the [32³ profiles](../repeat/PROFILE.md)
the gravity refresh consumed about half the stellar source time.
When births or first seeding invalidate the old work table, distributed
TreePM currently pays for a full walk to choose its partition, then a
second walk for gravity. Test an opt-in alternative. Keep the first
count-balanced partition, compute gravity and requested potential
together, and use the measured interaction counts for subsequent
partitions. Apply the same rule to every construction without prior
work, including initialization. Keep the normal measured policy and
the two-pass counted control available. An irregular cluster can have
very uneven work at equal particle count.

## Conditions and decisions

Require formatting and targeted Clippy. Check counted versus single-pass
forces and potentials by ID, trajectory bits and adaptive bins, previously
supplied work, and collective rejection of mixed policies. Use a separate
REANA workflow per test with one worker per simulated rank. Run the
existing measured versus counted force and trajectory controls too.

After these pass, compare the ordinary counted driver and the single-pass
driver from one Linux release build on eight ranks in the
[16³ empty-owner case](../PROTOCOL.md). Retain the original dense model,
bounds, generated initial conditions and two-step schedule, including
the live hole, loading 10⁸, wind fraction 0.25, particle clocks and
energy transfers. If both pass, run the same pair on four and eight
ranks at 32³ and continue the original [four-rank seed](../repeat/evidence/seed4.xz)
on eight ranks with single-pass gravity. One REANA workflow per case,
all ready peers concurrent, one CPU per MPI rank, one Rayon worker
per process, one thread in other libraries, 12 GiB per workflow,
900 seconds per case. Request Linux x86-64, MPICH and binary64 arithmetic.

Apply the parent per-layout physical and ledger criteria, including
positive sink heating, wind reserves, 10⁻¹¹ relative material limits,
exact particle bin choices, canonicalized physical payloads and source
histories. Require byte prefixes on restart. Compare application traffic
sent in mass refresh, total source and driver time, slowest mass refresh
time, and process memory. Count remote words once at the sender. Check
global sends equal receives. Report a reduction in refresh traffic only
if the observed byte totals fall on both 32³ layouts. Keep each time
as a single observation. These short single-node integrations do not
measure multi-node scaling or validate the stellar prescription.
