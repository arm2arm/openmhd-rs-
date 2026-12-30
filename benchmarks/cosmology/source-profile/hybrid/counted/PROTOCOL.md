# Control for wall time in the TreePM partition

30 December 2026. After the failure in the [threaded study](../PROTOCOL.md)
and the first [same-binary repeat](../REPEAT.md), test whether the
existing counted-work option restores repeatable traffic. This is a
separate diagnostic. Keep all earlier verdicts.

Offer an explicit profiling prefix that sets `TreePmBalance::Counted`
for the calling thread during the driver, including construction,
drift and recovery. No field, force or file format changes. Preserve
the ordinary measured choice. The counted policy both ignores wall
time and uses its own rule for the smallest walks. This comparison
cannot isolate those effects individually.

1. Check the execution scope, isolation, restoration on unwind and
   the existing walk, bin and pace controls. Run each Rust test on
   REANA with 3 GiB and one CPU (two for thread isolation).
2. On passing preflight, use one MPI executable for independent jobs.
   Repeat the [original](../../PROTOCOL.md) 16³ direct run on two and
   four ranks, each with one and two Rayon workers per rank. Repeat
   four ranks and one worker again. Resume the same two-rank checkpoint
   on three ranks with one and two workers. Use one CPU per worker,
   8 GiB per job and the same 900 s bound. Also repeat a four-rank,
   single-worker run with the ordinary profiling prefix.
3. Require the physical files (excluding the timing history) and
   clocks to match the original at fixed MPI size. Verify receipts,
   team sizes, phase coverage and balanced transfer counts as before.
   Within each counted rank layout, require identical aggregate sent
   bytes and reduction input bytes for every measured phase. Report
   all discrepancies. Comparing traffic to the measured policy is
   descriptive only. No timing target or change of production defaults.
