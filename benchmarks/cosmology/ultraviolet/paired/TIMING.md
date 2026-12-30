# MPI timing measurements for the paired histories

Use the already recorded per-process output from the [paired experiment](PROTOCOL.md).
This is a secondary analysis, specified after inspecting the beginning
of the first high-resolution trace. There is no speed or scaling gate.
Run the reduction on REANA. Do not repeat an evolution to collect timing.

The MPI measurement covers the profiled driver on each invocation, with
eight processes, one compute thread each and counted gravity work. Check
the number and order of all epochs, the MPI team, shared memory domain,
peak memory, invocation counts, source calls and equality of logical send
and receive totals. Require every profiled process in every interval.
Check each trace against its logged digest and the source history. The
[driver](../../../../apps/openmhd-mpi/examples/cosmic-box-mpi.rs)
reports the per-process Linux peak resident size. Zero denotes a missing
measurement. The [peer counters](../../../../crates/mhd-parallel/src/peers/profile.rs)
count logical payloads and time inside peer operations, including waiting.

For each trajectory, sum the maximum elapsed time among ranks separately
for every step. Report the mean per step and the corresponding ratios for
the stellar source step, local source cells, gravity, and checkpoint
loads and saves. Count a missing initial load as zero. These timings are
inclusive and maxima can belong to different ranks. Do not sum phase
ratios into a total. Quantify local source imbalance by the sum of step
maxima divided by the sum of step means for that phase. Report peer
time as a fraction of summed rank elapsed time. Report logical sends
without self copies in bytes separately from reduction operands.

The deliberate restart at each step loses reusable state and incurs
extra synchronization and disk traffic. Process startup, MPI startup
and the Python harness fall outside the driver timer. These timings
describe these jobs on shared workers with one process count. They do
not establish a strong-scaling curve or a multi-node result.

## Replay

For each resolution, collect the original `progress` files as described
in [the replay notes](REPLAY.md). With `P` and `ROOT` set as there,
run `python -B "$P/stage_timing.py" "$ROOT" 32` and the same command with
`64` when the corresponding traces are complete. Submit each printed
directory as one REANA job with one CPU and 2 GiB and retrieve the listed
outputs and log. Append the desired destination directory as the last
argument to the same staging command to collect its verified records.
The analysis reads a byte-for-byte copy of each original trace. The
workflow number, output receipt and trace hash are in its input manifest.
