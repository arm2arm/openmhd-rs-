# Active winds with empty owners and eight active gas partitions

30 December 2026 UTC. This is a fixed-step-count engineering comparison
for the [distributed source driver](../../../../docs/galaxy/COSMIC_MPI.md).
The [earlier controls](../PROTOCOL.md) used 16³ gas cells in groups of
1,024. At eight ranks four owners have no gas. Test both that extreme
and a larger uniformly populated box. Use one combined build of the
batched matcher, wind checkpoint accounting and history preflight.
Require their separate REANA controls before the comparison.

## Jobs

Use the original dense 50 comoving Mpc/h fixture, kinetic fraction 0.25,
loading 10⁸, a from 0.01 to 0.010101, active K08 with anchor 4095 at
0.0101, aperture 245 kpc/h, seed 17, target 10⁻¹², h = 0.678, joint
particle clocks at 6 × 10⁻¹⁴ with maximum bin 8 and counted gravity
partitions. Use one MPICH process per CPU, one Rayon worker per process,
one thread in all other libraries, 12 GiB per job and a 900 second bound.

1. Repeat the 16³ case on eight ranks. Continue the *original* two-rank
   [seed](../evidence/seed2.xz) on eight ranks in another job. Try a
   truncated wind history from the same seed in a third job. Require
   collective refusal before any file changes. These first three jobs
   test cross-build restart and end-to-end integration of the guards.
2. On their success repeat the two-step run with 32³ cells, 32³ dark
   particles, 64³ particle mesh and softening 0.0625 comoving Mpc/h on
   four and eight ranks. All other settings are unchanged. Each owner
   has 8,192 or 4,096 gas cells respectively.

Each case gets an independent REANA workflow. Submit all ready jobs
together. Keep the 16³ and 32³ comparisons separate. These initial
conditions change with resolution and have a nearly tied potential
minimum. No convergence or scaling claim follows.

## Decision

At each size require two completed steps, one birth per cell and
interval, an active sink with positive accretion and heat, a positive
launch count and reserves, the [parent ledger](../verify.py) and
[material](../../source-driver-mpi/audit.py) limits (10⁻¹¹ relative),
matching particle clock decisions and matching physical hashes, birth
and sink rows, per-cell credits and wind tables between layouts. Use
the 16³ one-rank reference from the first study. Require no lost or
duplicate history on restart. Compare thermal totals with the parent
tolerance. Record every missed check. Measure application bytes, offer
rounds, opening bins and slowest rank time in wind pairing. Report
hardware allocations and single observations only.
