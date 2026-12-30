# Which rank limits a moving wave?

[Comparison rules](PLAN.md) were committed in `78750b0f8` before any
new measurements. **No new wave or timing run is reported here.** This is
the measurement path for #553 in #552. It preserves the geometry, ownership
and solver, including the duplicated sweep solve, near faces, direction
precision and projection history. The short interval makes no qualification
of waves over a period, gauge convergence or magnetic collapse.

## Evidence available now

Run `python3 -B reduce.py archive` here. It pins the digest of
[layouts.tsv](../layouts.tsv), selects four ranks per node, verifies the
common checkpoint and iterations per size, and reports the archived maximum
MACRO seconds. The cost column extrapolates eight launches **at each layout**
from one interval each, excluding startup, diagnostics, output and overhead.

<!-- replay: python3 reduce.py archive -->

| N | Archived build | Iterations | 4 nodes (s) | 8 nodes (s) | Ratio | 8 launches (core h) |
|---:|---|---:|---:|---:|---:|---:|
| 64 | 33365ec2v3 | 10156 | 123.017 | 90.417 | 1.361 | 129.64 |
| 128 | 33365ec2v3 | 17087 | 1180.266 | 769.602 | 1.534 | 1160.31 |

The [29 earlier cases](../intervals.tsv) have printed STATE values and
different builds or layouts. The #509/#510 rows above have no per-step
traces, rank distributions, binary hashes, complete command and environment,
launcher wall or repeat noise. Keep both archives separate from the new
control at `a0bf96698`. At 128³ on eight nodes the [rank-zero
account](../README.md#fewer-processes-with-more-threads) gives 510.9 s
in solve including initialization. The preconditioner (103.7 s), halo
(83.7 s) and sums (46.3 s) are inside that total. The 277.2 s difference
includes all other solve work. No subtraction recovers the initial solve,
the critical rank or exposed communication in the 769.602 s interval.
The printed 23.3 GB is a rank-zero sample. Neither removable cost position
can be filled yet. Seek a paired full-wall reduction with the isolated
halo-overlap experiment in the plan. A drop in wait without a resolved
gain falsifies that performance claim.

The full-domain memory exposures are already visible in source. A reuse
image holds 352 bytes/cell plus headers (704 MiB at 128³), including
192 bytes/cell of history. Every rank builds the image and its parent.
The six full complex-double symbols for setup occupy 96 bytes/cell
(192 MiB at 128³) before considering modes, FFT scratch or the live state.
Gas/potential/cleaning alone occupy 72 bytes/cell. The graph with two
16-byte entries per edge and the cell and face arrays can also dominate.
Actual capacities, simultaneous lifetimes and their order by peak RSS
remain unmeasured.

## Capture after authorization

Use one shared, fresh absolute directory outside the source tree on Linux.
Run from the root of a clean checkout at the reviewed profile SHA with the
frozen compiler, stock release settings and Open MPI, with the same Python
and filesystem on every node. The wrapper uses git archive and two isolated
targets. It never submits jobs. Keep both binaries, manifests and raw folders.
A uses the unchanged baseline. B additionally builds `wave-profile` and
sets `OPENMHD_WAVE_PROFILE=1`. Existing commands are unchanged.

```sh
P=benchmarks/m2/shared-solve/profile
REV=$(git rev-parse HEAD)
python3 -B "$P/capture.py" build "$ROOT" A a0bf966983b82d04b23be664dd34d7952eaf9d73
python3 -B "$P/capture.py" build "$ROOT" B "$REV"
# Run the synthetic reducer preflight, then one independent case per p.
python3 -B "$P/test_profile.py"
python3 -B "$P/capture.py" capture "$ROOT" 16 "$p"  # p = 1, 2, 3
python3 -B "$P/reduce.py" parity "$ROOT" "$REV" > parity.json
# After parity, one allocation per (N,p) pair, four ranks per node.
python3 -B "$P/capture.py" capture "$ROOT" "$N" "$p"  # N = 64,128 and p = 16,32
python3 -B "$P/reduce.py" campaign "$ROOT" "$REV" > campaign.json
```

Set ROOT, N and p as above in each workflow. Hold every sequence on the same
nodes. The four larger workflows each recheck parity and may run concurrently.
Stop escalation on any failure. A failed launch lacks a completion manifest.
Keep its directory and logs, and retain every failed control in the report.
No elapsed-time limit is a scientific pass criterion.

| Requested work | CPU allocation | Memory budget | Wall budget | Core-hour ceiling |
|---|---|---|---|---:|
| Two release builds | 8 cores each | 32 GiB each | 30 min each | 8 |
| Synthetic preflight | 1 core | 1 GiB | 6 min | 0.1 |
| 16³, 3 independent AB pairs | 3, 6, 9 cores | 4 GiB/rank | 10 min per pair | 3 |
| 64³, 8 launches each on 4 and 8 nodes | 192 and 384 cores | 128 GiB/node | 40 min per layout | 384 |
| 128³, same repeats and layouts | 192 and 384 cores | 256 GiB/node | 320 min per layout | 3,072 |

These are proposed reservation caps (3,467.1 core hours total), including
headroom for unmeasured costs. Allow at least 14 GB of checkpoint space
plus builds and logs. Existing full restart/layout suites and any candidate
timing require separate approval. Neither these caps nor the archive
extrapolation constitute a reservation or measured cost.

## Reading the result

- A rank wrapper records host, CPU model, online topology, affinity and
  Linux child maximum RSS in bytes. Checkpoints and rank stdout are
  separately verified. The launcher clock surrounds mpirun, including the
  same Python wrapper on both sides, rank-zero rename, log and profile I/O
  and MPI shutdown. It excludes compilation, queue time and reduction.
- WP records are per-rank and sealed. Windows 0 and 1 are startup and
  opening diagnostics. 2 is planning, 3–10 are accepted steps, 11 is the
  macro tail, 12 closing diagnostics and 13 checkpoint and teardown. The
  2–11 clock uses the exact MACRO instants. A has only the legacy eight-step
  count and endpoints. B requires eight individual end times, work records,
  and an iteration sum equal to MACRO. The driver clock starts after MPI
  initialization and ends before trace serialization.
- `stages` reports median, maximum, maximizing rank and that window's
  slowest rank contribution for each exclusive stage, in seconds.
  `inclusive_solve_seconds` is separate and includes nested work. Compare
  its driver sum per rank to the rounded `legacy_solve_seconds`, which
  exclude outer timer bookkeeping. The old timer can be absent on one rank.
  A stage change charges elapsed monotonic time only to the current
  innermost scope. Rayon work overlaps the foreground and gets no additional
  wall charge. `other` includes unmarked work. The inventory scan is timed.
- Cell search covers index construction. Multi-rank clip includes candidate
  visits. Cell joining and faces cover topology and publication. On one
  rank joining includes clipping. Face flux includes traces and scatter.
  Scalar products include local sums. Fourier covers local preconditioner
  work outside transpose packing, messages and the MPI call. Sweep FFT and
  setup FFT are separate. A foreground blocked on the MPI thread incurs
  `link/caller` for handoff, buffer work and checks outside timed MPI.
  `mpi_post` covers point-to-point posting, `mpi_wait` wait-all and
  `mpi_gather`, `mpi_lengths`, `mpi_sum`, `mpi_max` the blocking
  collectives. These measure exposure on the calling thread, including
  progress, copies and skew. They cannot distinguish network latency
  from late arrivals or guarantee that no background work overlapped.
- WP peer fields are window, operation, caller, peer, send and receive
  calls, sent and received bytes. Exclude self. Count nonempty point
  messages, one logical contribution per partner per collective including
  reduction chunks, and eight bytes per transported word (also for packed
  f32). These are logical payloads. Validate reverse traffic before
  summarizing. `mpi_calls` counts wait-all and posting batches separately
  from the peer message counts. Keep raw logs with the JSON.
- `work` distinguishes geometry ranges from plane ownership (uneven
  three-rank case), remote cells with faces from actual projection
  imports, and retained from global faces. Work and storage counters
  use per-window maxima except step iteration totals. `rank_peak_arrays`
  lists named element capacities or slice/payload bytes. `full.` denotes
  global extent including sparse headers and workspaces, `tmp.` transient
  storage. A joined MPI buffer may carry a full-domain vector. Groups
  can alias, recur and be live at different times. This inventory excludes
  allocator overhead, map nodes, some fit and worker scratch, runtime
  allocations and MPI internals. Use rank high-water marks for process
  peaks. The largest host sum bounds concurrent RSS from above.
- Each layout retains raw runs and matched signed overhead, ratio, range
  and noise floor for launcher and interval. Repeat 0 is excluded from
  timing statistics. No savings ranking is produced from counters alone.
