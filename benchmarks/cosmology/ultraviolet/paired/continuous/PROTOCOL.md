# Continuous execution at common source times

A diagnostic on the first repeated-start 64³ trajectories showed a
large cost for loading gravity and checkpoint state at every interval.
The optional `--source-stops` flag constrains the usual solver from
above at each requested scale factor, with no change to physical
timesteps, random draws, output epochs, stability limits or defaults.
At a requested boundary measure the box as at the end of a run.
Avoid extra checkpoints there. The ordinary endpoint, timed backup and
restart policies still apply. A run can end at any of the listed times.
A restart must supply the original complete schedule, including its
prefix. Every rank must agree on all arguments. The sidecar contains the
canonical binary64 values printed in decimal. No change to snapshot layout.

## Tests registered before submission

Build the serial and MPI examples on REANA. Require successful format,
Clippy, compilation and, for MPI, dynamic linkage checks. Use separate
workflows for every test below, running one compute thread per process.

Start the small manufactured 4³ source fixture at a = 0.01 with synthetic
UV, h = 0.678, target mass 0.1 and seed 17. Request scale factors
0.0100001, 0.0100002 and 0.0100003. The gas is still dark. Check the
serial shared clock and the two-rank particle-block clock with winds.
Compare the original three invocations, a continuous run and a restart
after the first boundary, keeping the same rank layout within each
comparison. Require exactly three steps visiting the three listed times
and exact agreement in final checkpoint bytes and the source, box and
birth histories. Also require an uninterrupted two-rank dark-block run
to visit all three epochs.

Reject missing, repeated, descending, non-finite, out-of-range and
duplicate-option lists, epochs at the starting scale factor and a requested
end outside the list. Reject differing rank arguments before initialization.
Reject changed and omitted schedules when resuming and require unchanged
folder contents on rejection. Retain the scheduling failure if a numerical
limit inserts any additional step in these fixtures.

The [paired experiment](../PROTOCOL.md) uses the original restart driver.
If a worker times out, preserve the attempt, report the change in execution
mode and check continuous against repeated execution before using a new
result. Require the exact 27-step UV reference and distinguish both
executables. Keep timing records for the two execution modes separate.
