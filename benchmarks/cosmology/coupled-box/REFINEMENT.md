# Separate time and force resolution after the fixed-PM comparison

The [spacing test](SPACING.md) passed, but the cold gas amplitude error
increased between 16³ and 32³. Keep its executable, softening 1/16,
clock convention, initial state and analytic reference. No new growth
tolerances are inferred from those runs.

* At 16³ and 32³ separately, halve the log step from 8 to 16 intervals
  at PM 64³. At the original 8 intervals increase PM from 64³ to 96³
  then 128³. Use θ = 0. Check each run against the original phase,
  mass, work, impulse, positivity and 2% amplitude requirements. For
  each pair require less than 0.1% change in either final growth factor
  when halving the step, and between PM 96³ and 128³. Report signed
  growth errors and the 64³ to 96³ changes as well. This isolates a
  change in the force split and PM resolution at fixed softening.
* Separately probe θ = 0.3 and 0.5 on the static 16³ offset run at
  PM 32³ and 8 steps. Use the original static limits and a 0.1% final
  amplitude change limit against the fully opened case. Record whether
  groups were actually used. Treat any row without groups as a coverage
  test only, even when the amplitude agrees exactly.

Run each case as its own REANA workflow with eight threads. Verify input
and output hashes. Preserve the earlier measurements. Do not start a
nonlinear run or adopt a multipole tolerance on this evidence.
