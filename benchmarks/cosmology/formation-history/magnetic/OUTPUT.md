# Stellar magnetic output under a time limit

31 December 2026 UTC. The weak-field measurements use the earlier
executable identified in their own receipts. This regression checks
subsequent output changes separately. Do not mix their executables.

Before the change an expired time allowance on the very last step
could leave a restart without the final gas and magnetic samples.
Repeat a small manufactured source case with two outer endpoints
and zero hours per invocation. Force a stop after the first step,
then restore the accepted history on three ranks after a two-rank
write. Require all ranks to report a stop the first time and completion
the second. The last restart must equal the final gas checkpoint.
Require all 64 nonzero field samples, three 26-column history rows,
a single entry for each source interval and an exact match to the
uninterrupted field, source table and final gas checkpoint on three
ranks. Ignore history wall time. Use 4 CPUs and 6 GiB per independent
MPICH job with one worker per rank.

Repeat the [dense cases](MPI.md) against the original physical
measurements and run the changed stellar and divided field suites.
The driver must complete collective field diagnostics before rank zero
can fail to write a history row. The stellar driver must reject
diagnostic holes instead of reporting their zero placeholders as
physical fields. Retain the gas-only reporting convention.
