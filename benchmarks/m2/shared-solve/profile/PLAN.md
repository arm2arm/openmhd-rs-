# Moving wave comparison v1 (#553, #552)

Frozen on 30 December 2026 before new measurements. No allocation requested.
Historical runs are context only. Keep the failed AVX2 whole-file check and
the failed launcher in the [original record](../README.md). No change to
M2/M3 acceptance, restart compatibility or numerical tolerances.

## Controlled experiment

A is the unmodified MPI example at a0bf966983b82d04b23be664dd34d7952eaf9d73.
B is that source plus only #553 instrumentation enabled. Use clean trees,
locked release builds of moving-wave-mpi, Rust 1.101.0, fat LTO, one codegen
unit, large-geometry-budget, RUSTFLAGS="-C target-cpu=x86-64-v3", one
Open MPI installation. Archive source revisions, executable and canonical
input SHA-256, rustc -Vv, flags, MPI version and transport, CPU model,
node names, physical cores and actual per-rank affinity, rank and thread
counts, stdout by rank, checkpoint and launcher wall time. Hold hardware,
placement, filesystem and libraries fixed within pairs. OMP and threaded
math libraries use one thread each. Disable SMT. Follow PARALLEL_HPC.md
for transport. Record any deviation as a separate experiment.

Use exactly `standing N jitter sampled reuse 128 3 1 T state.bin` from
initial conditions, no restart. SHA-256 input is the first nine tokens
joined by single ASCII spaces without newline. The first seven are the
ladder identity. Periodic unit box, C02 jitter seed 20261122, index
(i*N+j)*N+k, ID words (73,index), prescribed cyclic shear, projected
compact averages, lattice correction with four earlier projections,
mixed directions, f64 state. First macro only, eight accepted steps.

1. Gate on N=16 with 1, 2 and uneven 3 MPI ranks on one host, T=2,
   three physical cores/rank. One A/B pair each, correctness only.
   #554 should preserve the same global IDs, positions, image keys,
   oriented faces and volumes on these layouts. Compare every owned row
   to the full reference by persistent ID and check ghost completeness.
2. Then N=64 and separately 128, four and eight identical 48-physical-core
   nodes (two 24-core sockets), four ranks/node, 12 cores/rank, T=11,
   one core budgeted for MPI. Use ppr:4:node:pe=12 and bind to cores.
   Run one complete warm-up pair per layout, retain it outside statistics,
   then three measured pairs BA, AB, BA in the same reservation. A fresh
   process per launch, no warm-up steps in the measured interval.
3. For each follow-up compare one isolated change to A with profiling off
   in both timing builds. Repeat parity and pairing after integration.
   Keep the same gates, run the existing layout and rank-changing restart
   checks before qualification. These eight steps cannot qualify a period.

## Validity and decision

Require successful exit and one complete trace per rank. Match all printed
STATE values at both times (including raw, analytic and paired RMS for
cell LS, arithmetic-face and limited-face divergence), MACRO except timing,
MEAN and BUDGET, iteration counts and accepted endpoints. Keep GCL ≤1e-12,
driver true residual ≤1e-9, solver target 1e-11, positive density and
pressure and scaled gas drift ≤1e-10. Preserve the earlier six-digit
historical comparison separately where data exist. Require identical whole
checkpoint bytes for the same binary and input physics across layouts.
Across binaries verify both nested reuse checkpoint seals, compare every
byte except source and executable fingerprints and their two dependent
checksums. Never modify a checkpoint for restart. Reject missing, extra,
duplicate, nonfinite or inconsistent observations. Retain all failed runs.

Report each launch wall time including startup and output and the maximum
rank MACRO duration excluding both. Keep per-rank startup, eight steps,
macro remainder, diagnostics and checkpoint windows distinct. Reduce
exclusive stage time by rank before taking medians and maxima. Show the
actual slowest rank's breakdown. Do not sum maxima, add nested timers,
interpret blocking collectives as pure idle time or charge concurrent work
twice. No phase barriers. Report per-rank peak RSS, mean and maximum,
and worst sum of rank peaks on one host as an upper bound on coincident
rank RSS. Distinguish array capacities from RSS and logical MPI payload
from physical wire traffic.

Report all signed paired differences and ratios, median and range, for
both durations. Report B−A as overhead, including profile output in full
wall. Timings alone have no pass limit. Call a gain resolved only if all
three paired savings are positive and their median exceeds both the range
of A times and absolute median profiling overhead for that duration.
Rank removable seconds only from matched isolated changes by median
full-wall saving at eight nodes, with interval and four-node regressions
shown alongside. Fewer than two resolved changes leave places unranked.
Stage occupancy on the slowest rank is a lead only. If exposed halo wait
is large, test #555 interior products during exchange against the same
nonoverlapped schedule. Unchanged end-to-end time rejects the gain even
if bytes fall. If repeated sweep work is larger, test #556 independently.
