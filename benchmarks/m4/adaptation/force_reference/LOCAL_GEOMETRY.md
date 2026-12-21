# Owner-local geometry during adaptive gas and particle kicks

20 December 2026 UTC · [Gravity schedule and first comparisons](HELD_SLABS.md)

## Timing diagnosis

Slurm jobs 7235–7241 used temporary timers at 7888363b on the
existing first-block driver. Six profiled traces agreed with the
unmodified mixed or fine reference. Native checkpoints also matched
within each schedule for the profiling build. Each rank used one
CPU. At four ranks the slowest process spent 67.32 s advancing 16
gas ticks out of 74.34 s elapsed. Opening took 33.73 s and geometry
during the ticks took 33.18 s. Rebuilding the tessellation accounts
for 32.30 s of the latter. The distributed force calls including
final gathers took 0.057 s in total. The two-rank run without slabs
took 74.22 s. Serial elapsed time was 70.76 s. These single observations
identify where the run spent time. The profiling code is separate
from the following candidate.

## Checks specified before measuring the candidate

The previous gravity path calls `distribute_routed` for the moving
gas at every subinterval. Test the existing `distribute_local_lloyd`
route instead. Keep particle and gas sources, weights, masked
solves, gas caps, Lloyd iterations, geometric certificates, fluxes,
checkpoint encoding and physical acceptance thresholds unchanged.
Use the same 8³ long force on 64 gas cells and 64 particles before
mass edits in the periodic unit cube. Keep the 5/3 ideal gas, G = 1,
binary64, fixed scale factor and interlaced cutoff 3.

1. Check the allocator and full gas endpoint against a serial
   post-split run after rejecting and retrying an unavailable force.
2. On two nodes compare both geometry paths with the same executable
   for the first mixed block at two and four ranks. Include the
   fine-clock control and a serial reference. Require complete
   native bytes and all recorded physical values to match for each
   schedule, including the independent divergence readings.
3. After the opening checks, resume on four ranks from a two-rank
   file through block four. Require the uninterrupted endpoint, each
   owner commit, pending transfers and the original work limits.
   Report elapsed time and rank memory. Retain all failed attempts.
   This test does not qualify long-term gravity or distributed storage
   of the complete synchronized mesh.

## Initial topology stop

The original 4³ unit test in job 7259 split one site on a regular
grid before enabling Lloyd motion. A non-simple vertex stopped the
step before the injected closing force. Slurm 7263 reproduced the same
geometry error on the new route, the original owner route and the
serial path. Each left the post-split parent unchanged. Keep this
failure as a rejection control. Job 7264 used the existing live
benchmark's irregular sites and interval of 2⁻²⁰ with the same
single-site split. The closing callback was reached, the failure
restored the parent and the retry matched four serial events and the
native endpoint. This does not resolve a non-simple moving vertex.

The next pilot used the normal adaptive MPI transport. Jobs 7273,
7275 and 7277 stopped at the direct communication plan check before
any accepted endpoint. The original owner driver enabled peer halos
but selected a dense transport. The local Lloyd path also needs
sparse delivery for its restricted projection. The new selector now
requests both settings, preserving the original routes. No validity
check or physical threshold changed.

## Matched comparison

The retest on 20 December used the same release executable at
`6f7f9daa9b` for all modes. Build 7265 checked the identical library
at `ffc5de085e`, with 1,152 release workspace passes and 10 release
cases ignored. Build 7282 passed 38 MPI tests including the new
communication selector. Both passed formatting and strict Clippy.
The MPI failure was reproduced at 19:26:55 UTC. Independent check
7290 accepted all seven opening controls at 19:34:13 UTC, 438 s later.

| Job | Mixed blocks | Ranks | Geometry | Elapsed s | Peak rank KiB | Pending transfers |
| --- | --- | ---: | --- | ---: | ---: | ---: |
| 7283 | 1 | 1 | serial | 69.17 | 31,788 | 0 |
| 7286 | 1 | 2 | routed | 72.25 | 180,312 | 8 |
| 7285 | 1 | 2 | local | 38.11 | 178,472 | 8 |
| 7288 | 1 | 4 | routed | 72.94 | 182,752 | 20 |
| 7287 | 1 | 4 | local | 24.38 | 179,596 | 20 |
| 7292 | 1–4 | 1 | serial | 259.81 | 31,788 | 0 |
| 7293 | 1–4 | 4 | routed | 268.30 | 183,772 | 88 |
| 7294 | 1–4 | 4 | local | 83.85 | 180,316 | 88 |
| 7295 | 2–4 | 2 → 4 | local | 64.08 | 180,024 | 68 |

The four-block ratio is 3.20 against the previous four-rank
implementation and 3.10 against serial. These are single runs with
one thread per rank. They compare two implementations of the same
two-level gas clock and three-level gravity clock. They cannot
establish a benefit from using individual timesteps. The fine-gravity
controls 7284 and 7289 took 69.20 s serial and 38.03 s on two ranks.
Neither gas clocks nor the physical solution changed between routes.

Review 7296 verified exact recovery at 62 cells after three merges
and a split. The full four-rank runs each received 6,970,504 bytes
for gravity solves plus 222,720 for kick assembly. These counters
exclude mesh communication. The last joint defect was 4.34e−18.
The same three independent divergence errors remain above 1e−10.
Review 7318 checked the timing and solver archives and rejected a
truncated checkpoint, a lost owner update and a lost force sample.

## Extended comparison specified after the four blocks

Use the identical mixed-clock executable to repeat the sixteen-block
interlaced trajectory in serial and with local geometry on two, four
and eight ranks across two nodes. Resume the two-rank block-one
checkpoint on eight ranks. Require all scientific trace entries to
match the previously verified 16-block run, every owner ledger and
kick to pass, and the final native files to be identical. Measure
time, memory, gravity traffic and pending migration for each layout.
Preserve the previous failures and stop on any disagreement. This
comparison does not test collapse.

## Reproduction

The [geometry archive](../../../../tests/reference/m4_adaptation/6f7f9daa9b/geometry.zip)
stores the six timing cases and eleven solver cases through block four.
Run `python3 -B benchmarks/m4/adaptation/force_reference/test_local_gravity.py -v`
with Python 3.12. Replace `-v` with `--report` for the individual
measurements. All times are elapsed seconds on the slowest rank. RSS
is the largest reported process high-water mark, in KiB.

For the profiling build apply the
[timer patch](../../../../tests/reference/m4_adaptation/6f7f9daa9b/profile.patch.gz)
to a clean checkout of `83a7fc9e` with `gzip -dc profile.patch.gz | git apply -`.
Build the same locked `adaptive-mpi` example as in [the earlier run](HELD_SLABS.md#reproduction).
Use serial mixed and fine, two-rank mixed with shared gravity, two-
and four-rank mixed slabs, and two-rank fine slabs at block one.

For the new route build the uninstrumented example at `6f7f9daa9b`.
Use the same settings, a fresh output directory and one worker per
rank. Run the seven first-block cases on separate allocations.
Repeat the serial and two-rank local commands with `fine` and new
destinations. Compare those two files to each other. Check the two
routed openings by removing `local-` and compare against serial.

```sh
"$exe" serial new owner-density-live8-pair3-mixed-one "$out/serial1"
mpiexec -n 2 "$exe" 1 new owner-density-local-slabs-live8-pair3-mixed-one "$out/start"
mpiexec -n 4 "$exe" 1 new owner-density-local-slabs-live8-pair3-mixed-one "$out/test"
cmp "$out/serial1" "$out/start"
cmp "$out/serial1" "$out/test"
```

After the opening checks, run the four-block serial and routed
controls from [the earlier comparison](HELD_SLABS.md#reproduction).
Use the same uninstrumented executable throughout.

```sh
mpiexec -n 4 "$exe" 1 new owner-density-local-slabs-live8-pair3-mixed-four "$out/local"
mpiexec -n 4 "$exe" 1 "$out/start" owner-density-local-slabs-live8-pair3-mixed-four "$out/retry"
cmp "$out/serial" "$out/local"
cmp "$out/local" "$out/retry"
```

## Sixteen-block results

The direct runs used the same executable, numerical settings and
sampling schedule. Rank-changing recovery used the two-rank opening
from 7285. Slurm 7325 matched the full 16-block diagnostic trace
to the independently checked slab control. All five final native
files agreed byte for byte. The gas ended at 72 cells after 3 merges,
11 splits and two blocks without an edit. The maximum final joint
defect was 5.21e−18 or less.

| Job | Ranks | Elapsed s | Serial / elapsed | Peak rank KiB | Solver bytes | Assembly bytes | Pending transfers |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 7320 | serial | 1,141.32 | 1.00 | 34,088 | 0 | 0 | 0 |
| 7321 | 2 | 578.64 | 1.97 | 179,332 | 15,153,240 | 278,440 | 212 |
| 7322 | 4 | 353.84 | 3.23 | 184,844 | 30,934,592 | 917,880 | 516 |
| 7323 | 8 | 231.66 | 4.93 | 188,912 | 52,549,656 | 2,527,000 | 988 |
| 7324 | 2 → 8 | 218.81 | — | 188,732 | 49,516,808 | 2,372,160 | 928 |

The last time covers blocks 2–16 only. The MPI cases spanned two
nodes with one worker per rank. Each time is a single maximum across
ranks. Solver and assembly bytes count gravity traffic across ranks
and exclude the moving mesh. No conclusion about production scaling,
large problems or the speed of hierarchical clocks follows. Replicated
state still limits memory scaling. The unchanged divergence peaks of
0.01433, 0.02185 and 0.02124 still exceed the 1e−10 criterion.

[The archive](../../../../tests/reference/m4_adaptation/6f7f9daa9b/geometry16.zip)
stores native endpoints and per-rank logs. Replay 7373 checks every
gas commit and kick, each scientific row and the native restart. It
also rejects a damaged file and the wrong starting point. Run
`python3 -B benchmarks/m4/adaptation/force_reference/test_geometry_recovery.py -v`
or use `--report` for the table inputs.

For fresh trajectories use the previous block-one checkpoint and
same build. Run the independent cases in separate allocations and
compare only after they all finish.

```sh
"$exe" serial new owner-density-live8-pair3-mixed-end "$out/serial16"
mpiexec -n 2 "$exe" 1 new owner-density-local-slabs-live8-pair3-mixed-end "$out/two16"
mpiexec -n 4 "$exe" 1 new owner-density-local-slabs-live8-pair3-mixed-end "$out/four16"
mpiexec -n 8 "$exe" 1 new owner-density-local-slabs-live8-pair3-mixed-end "$out/eight16"
mpiexec -n 8 "$exe" 1 "$out/start" owner-density-local-slabs-live8-pair3-mixed-end "$out/retry16"
for f in two16 four16 eight16 retry16
do
  cmp "$out/serial16" "$out/$f"
done
```
