# C3 source budgets across owner changes

Registered 30 December 2026 UTC from 1c318433a. In the earlier 64³
z = 1 host run the 8→16 restart and 16-rank direct histories differed
in cooled and scaled_thermal in both source rows, despite matching
physical particles and gas. At a = 0.501 the stored totals for cooling
were 10550482.545346407 and 10550482.545346413 in box energy units.
Keep that result and the failed z = 4 histories. No 64³ run here.

The ordinary summation of the 14 extensive G3 source fields inside
a rank rounds before combining ranks. Preserve the existing serial
loop, physical cell model, thermal prescription, eligibility, star draws,
ID ordering, duration and checkpoint format. For divided gas accumulate
the **individual** binary64 source terms, including signed stellar
momentum, exactly using the existing 68 base-2³² digit representation.
Apply one integer all-reduce and round once per field per step. The
positive and negative contributions must cancel before rounding.
Use the same formula for scaled thermal work, after the reduction.
Existing checkpoints preserve any discrepancy already accumulated.

Use locked offline Linux releases, no LTO and 16 codegen units. All tests
and evolutions run on REANA. Submit independent ready cases concurrently,
one workflow each. Give one thread to Rust tests, Rayon, OpenMP and BLAS
unless a thread-control test creates its own team.

1. Run separate small Rust controls with 2 GiB and one CPU per simulated
   rank or worker. Require exact bits through cancellation, underflow,
   ties, separated partial sums, reversed magnitude order and empty
   owners. Include values on either side of the 1024-cell batch boundary.
   Require rejection of nonfinite inputs and collective overflow.
   Preserve integer birth prefixes and prior positive mass tests.
   Repeat dense gas, thermal, forked owner restart, invalid source and
   source-thread controls. Require all before any actual MPI history.
2. Run the existing small [dense driver](../../source-driver-mpi/case.py)
   on 16³ gas and 16³ dark particles at a = 0.01, with the original
   zero-UV gas, K08, dark clock and star seed parameters from direct3,
   seed2 and resume3. Run direct3 and seed2 concurrently first. Supply
   the authenticated seed2 checkpoint to resume3 only if both passed.
   Use one CPU per MPICH rank and 4 GiB per job. Require identical
   complete sources.tsv, hole and ordered birth records, checkpoint
   bytes and all physical row hashes between direct and resumed runs.
   Preserve the earlier driver result, including any previous mismatches.
   No evolution beyond a = 0.010101 or larger catalogue is released.

This tests budget arithmetic and restart determinism. It does not
qualify the large host, collective scaling or the C3 physical model.
