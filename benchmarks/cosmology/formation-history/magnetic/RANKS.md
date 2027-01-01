# Rank count at fixed 64³ mass resolution

31 December 2026 UTC. Registered while the 16-rank zero-UV history
was complete and the two 16-rank UV histories were still running.
All three [32³ controls](RADIATION.md) are complete. No eight-rank
magnetic transfer of the larger parent has started.

Repeat the three [64³ transfers and evolutions](RESOLUTION.md) on
eight MPICH ranks, one worker per rank and 32 GiB per workflow. Keep
the same executable, parent, magnetic seed, physical inputs, stopping
conditions, output schedule and counted single-pass partition. Require
all transfer checks before evolving. Keep the existing 5% interpolation
test, source and field checks, mass limits and endpoints.

Compare equal-radiation outputs at eight and sixteen ranks. Report
exact equality or discrepancies separately for the physical row hashes,
magnetic diagnostics, source history, clock decisions and budgets.
Inspect per-rank field layouts and peak memory, and record inclusive
time, communication and block counts. A difference in elapsed time on
shared infrastructure does not measure isolated machine speedup.

If the driver's existing wall limit causes an early checkpoint, preserve
the interruption, resume that accepted history on the same rank count
and report segments separately. Compare the joined history at a = 0.205.
Keep an incomplete trajectory visible if the checkpoint cannot be
verified. Do not mix resolutions, change clocks or count a short run
as a final result.
