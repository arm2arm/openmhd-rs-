# Counting magnetic predictions in Peano–Hilbert weights

14 December 2026 UTC · [Assembly results](../README.md) · M3

The last two 16³ wave jobs recorded perfect balance in cell commits
but 1.50 times the average number of intermediate matrix entries on
the busiest rank in each window. Measure whether charging the two
scheduled owner predictions in addition to commits helps.

At the opening of each synchronized mixed window, weight a cell in
bin b by 2ᵇ plus twice the number of intermediate ticks. There are
2^(finest + 1) ticks, including one synchronized tick. At intermediate
ticks count one moving derivative and one magnetic field row for each
cell. These are counts of scheduled work. Neither past elapsed time
nor Krylov iterations may affect a decision. Face work retains its
own partition. Leave the existing model, 15% threshold and zero
owner change cost unchanged in the control. Preserve the threshold
and change cost units in the new comparison, with a work unit
representing one row or one commit.

1. Test the work identities from two through four bins and the
   threshold rule. Reject different models on different ranks.
   Recompute a pending restart on its new layout. No new state
   may enter a native checkpoint.
2. On nnewl2 compare both weight choices to serial with 8³ switching
   wave and regularized gas, including a pending four-to-eight rank
   restart. Check every tick and final native file. Require unchanged
   positivity, geometric conservation, projection, rejection and
   budget gates from the [parent plan](../PLAN.md).
3. After the smaller controls and release tests pass, repeat the
   16³ wave on four ranks of four and eight ranks of two, using
   separate two-node jobs with disjoint CPU masks. Use at least
   three paired repeats alternating which method goes first.
   Check the forecast against actual owned predictions and commits.
   Report peak/mean loads for commits, matrix entries and work,
   owner changes, peak memory, payload and wall time. Keep negative
   results. A lower peak alone cannot select a production default.
