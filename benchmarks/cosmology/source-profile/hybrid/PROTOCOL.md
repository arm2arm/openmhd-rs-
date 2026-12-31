# Thread the thermal solve within each rank

30 December 2026. Registered after `2e17f6fb4`. The [parent measurement](../results.json)
found no messages inside the cell solve, which took 4.335 s out of
10.404 s at one rank. Four of eight ranks had no owned gas. This
follow-up tests local CPU work independently of the gas partition.

Compute independent G3 cooling and draw outcomes on the existing
Rayon team. Bound temporary storage per rank. Preserve serial owner
order for the first error, stellar IDs, source accumulation, wind
credits and every gas update. Keep peer calls on the communication
thread. Leave physics, time limits, rank boundaries and checkpoint
formats unchanged.

## Before the driver runs

Run the ten existing stellar source tests, including fractional draws,
winds and restart, on REANA. Add exact single vs four-thread comparisons
of fractional draws and two failed cells in one batch, checking the
first error and retry. Run the existing three-rank joint clock recovery
and reader checks plus the active sink controls. One workflow per Rust
test with 3 GiB, four CPUs for the thread comparisons and one otherwise,
one test at a time per workflow and one thread per numerical library
except the selected Rayon team.

## Driver comparisons

Use the [same two-step experiment](../PROTOCOL.md) with the profile
enabled in every case. Repeat ranks × threads 1×1, 1×2, 1×4, 2×2,
4×1 and 4×2 with one CPU per worker requested. Add a 3×2 reader of
the original two-rank seed. Use independent concurrent REANA jobs,
8 GiB each and a 900 second limit. Use the same binary for every case.
Record team sizes on each rank and leave all other libraries at one
thread. Check the original physical hashes, birth order, sink, bins,
and all registered source, communication and profile checks.
At fixed MPI size require byte-identical physical checkpoints, birth
files, source and hole histories against the unthreaded parent, with
unchanged source-step remote word counts. For the reader compare to
the saved parent reader. The ordinary text history includes timings.

Report the maximum cell solve and driver durations for each layout.
The observed times are single measurements with uncontrolled host
availability. No speed or multi-node claim is an acceptance condition.
