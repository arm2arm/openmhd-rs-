# Moving magnetic waves on two nodes

14 December 2026 UTC · [Plan](PLAN.md) · [Results and checksums](../../../../../../tests/reference/m3_moving_owners/a78db83738/checks.json)

**The distributed magnetic correction reduced wall time on the
16³ MPI wave.** With direct delivery the median fell by 9.9% on four
ranks and 18.3% on sixteen ranks compared to solving the full system on
each rank. The fastest MPI median was 56.23 s. The single serial run
finished in 54.69 s. The earlier [8³ comparisons](../README.md) still
favour the common solver for those small problems.

Forwarding removed 48.0% of the inter-node vector payload on sixteen
ranks at 16³. It changed median wall time by less than 0.02 s on this
layout. Keep forwarding optional. The two repeated vector collectives
took less than one second in a roughly fifty-second advance. Further
speed work should measure the repeated geometry builds, magnetic
prediction and synchronized state on each rank. Peak memory still
exceeds the serial figure. This experiment used prescribed motion,
two nodes and one magnetic wave. M3 remains open.

## Two-node measurements at 16³

All 18 runs matched the 16-tick serial trace and final native file.
Wall time includes launch and output validation. Advance and vector
times take the slowest rank in each run, then the median over three
repeats. Vector time measures just the two repeated vector exchanges
and their validity reductions. The common path computes the correction
on each rank. Direct and forwarded use owner-distributed correction.
Peak memory is the maximum per-rank Linux VmHWM across repeats.
Advance bytes exclude output. The single serial run is a reference.
Each MPI layout has disjoint CPU masks within its job and across the
two concurrent allocations and the six active wave jobs at launch.

| Job | Ranks × threads | Correction | Wall s | Advance s | Vector s | Peak MiB | Advance MiB |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 2163 | 1 | Serial | 54.69 | 50.46 | — | 352.0 | 0.00 |
| 2164 | 4 × 4 | Common | 62.39 | 55.81 | — | 507.0 | 57.85 |
| 2164 | 4 × 4 | Direct | 56.23 | 49.80 | 0.909 | 507.7 | 1899.51 |
| 2164 | 4 × 4 | Forwarded | 56.34 | 49.89 | 0.919 | 507.9 | 1899.51 |
| 2165 | 16 × 1 | Common | 69.04 | 62.07 | — | 508.8 | 239.45 |
| 2165 | 16 × 1 | Direct | 56.43 | 49.51 | 0.775 | 516.2 | 4172.34 |
| 2165 | 16 × 1 | Forwarded | 56.44 | 49.53 | 0.764 | 514.4 | 4172.34 |

## Vector payload

The second column of byte counts measures the original inter-node
delivery. The third measures the inter-node part with forwarding.
Each difference agrees with the extra local deliveries. The total
vector column includes all ranks on both nodes and excludes scalars.
All byte columns are in MiB.

| Job | Mesh | Ranks | Total vectors | Direct across nodes | Forwarded across nodes | Extra local | Reduction across nodes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2162 | 8³ | 16 | 346.43 | 153.09 | 38.71 | 114.37 | 74.7% |
| 2164 | 16³ | 4 | 1518.46 | 966.13 | 690.85 | 275.29 | 28.5% |
| 2165 | 16³ | 16 | 3596.26 | 1328.43 | 690.85 | 637.59 | 48.0% |

## What crosses a node boundary

[The driver](../../../../../../apps/openmhd-mpi/examples/moving-owners-mpi.rs)
uses `Curve::PeanoHilbert` and the [retained owner rule](../../balance/README.md).
`MpiLayout::with_node_relays(false)` measures the direct vector
route. With `true`, the [sparse halo](../../../../../../apps/openmhd-mpi/src/transport/halo/relay.rs)
groups each row's remote subscribers by MPI shared-memory domain.
The row ordinal modulo the number of subscribers in each remote
group selects a receiver in sorted world-rank order. A global
exchange sends the row to that receiver and the owner's local
subscribers. A second exchange inside each receiving domain sends
copies to its remaining subscribers. The forwarder already needs
the row. It obtains no extra vector element. Idle peers still enter
collectives and a failed input is rejected globally before any owner
uses the result. Unchanged paths include the scalar products,
one-time halos, full exchange and the numerical methods.

The payload numbers count 24 bytes per delivered 3-vector. On these
two nodes each MPI shared-memory domain matches the Slurm placement.
The counts omit protocol overhead, collective metadata, control
messages and MPI's internal transport. No network counters were read.
A forwarded vector saves an inter-domain transfer at the cost of
a local one, leaving total application payload unchanged.

## Controls and reproduction

The periodic unit cube contains a prescribed moving oblique magnetic
wave, with unit permeability, γ = 5/3 and binary64 arithmetic. The
fast half changes after two of four windows of width 1/2048.
Each has four ticks and two cell bins. See [problem and method](../../README.md)
and [projection](../README.md). Keep the 1e-12 volume, 1e-10 budget and
1e-9 projection gates, zero rejected trials and positive pressure and
density. This is a fixed-incidence test with gravity disabled.

* Build `a78db83738` on nnewl2 with Rust 1.97.1 and Open MPI 5.0.10.
  Job 2159 passed the MPI release suite (26 tests) and strict Clippy
  for the library, tests and both drivers. Jobs 2160 and 2161 ran
  `moving-face-faults` with four ranks, first with direct delivery
  and then with `relay`. Both rejected invalid local inputs and
  recovered the native state. The preceding 917-test workspace run used
  the same root workspace sources and dependencies. The MPI crate has
  a separate manifest.
* Job 2162 compared serial, direct and relayed delivery on 8³.
  The relay resumed on 16 ranks from a four-rank checkpoint at tick
  two. Job 2175 [compared the native images](images.py) against the
  previous build's job 2144. Pending and final state matched across
  builds over 623,697 and 86,481 bytes respectively. Each file retains
  its own executable ID and checksums. Within the same build the
  comparison includes those bytes.
* [Run script](run.py) expects the release `moving-owners-mpi`
  executable as `driver`, [affinity.py](../../../../../cosmology/planar-gas/slurm/affinity.py),
  `revision` (full source commit) and `toolchain` (one version per line)
  in the job directory. Use one thread for external libraries, one
  CPU per worker, one independent Slurm allocation per layout and
  equal task counts on each node. Run `python3 -B run.py preflight`
  with 16 ranks before the one-CPU `serial` run. Then run
  `python3 -B run.py measure wave-SERIAL_JOB_ID` on 4 × 4 and 16 × 1.
  The launcher checks every rank's scientific trace, pending digest,
  CPU binding and final file against serial.
* [Replay](analyze.py) checks volumes using the original
  [direct auditor](../verify.py). For the two partial trajectories
  it uses job 2144's observed direct sends. It verifies all actual
  forwarded counts, identical recipient counts, cancellation of send
  differences over each action and per-domain byte totals before
  checking the corresponding direct graph. It verifies all worker
  masks against the Slurm snapshots. The node identifiers are anonymous.
  Run `python3 -B benchmarks/m4/moving-bins/owners/projection/relay/test_relay.py -v` from the repository root.
