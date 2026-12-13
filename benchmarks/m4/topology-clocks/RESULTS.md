# Gas clocks across moving 3D contacts

13 December 2026 UTC. See the [experiment and reproduction commands](README.md)
and [numerical method](../../../docs/NUMERICS.md#local-clocks-through-a-change-of-neighbours).
All results use 27 cells and one interval of length 1/256 in a periodic unit box.
The two machines use independent builds of the locked Rust 1.85.1 tree.
Newton runs use nnewl2 Slurm allocations of 48 cores with up to six
concurrent processes of eight Rayon threads each. REANA uses one workflow
per case, four threads and 5 GiB per evolution. Each process owns the whole
mesh. These runs measure numerical consistency across changes of neighbours.
They do not measure MPI scaling.

## Why the first trials stopped

The [initial run](../../../tests/reference/m4_topology_clocks/ff7e80ed0c/checks.json)
passed only the smooth control on both platforms. Newton jobs 1736 and
1737 wrote passing Rust logs but failed to serialize their launcher
receipts. Job 1738 verified the saved binary and ran the five controls.
The [automatic route](../../../tests/reference/m4_topology_clocks/c62a5b699c/checks.json)
on REANA passed one of six. Every changing path encountered the same
non-simple moving periodic vertex. The original topological curl has
no unique derivative through this Cartesian alignment.

The next candidate uses the existing periodic metric curl throughout,
with one-sided geometry rates at alignment. The predictor arrives from
the past side. The next interval starts on the future side. No gas,
mesh, budget or error limit changed. The default curl still rejects
the original ambiguous states.

## Uniform magnetized gas

[Revision c5ed453313](../../../tests/reference/m4_topology_clocks/c5ed453313/checks.json)
passed all six cases on Newton job 1740 and independently on REANA.
Both platforms recorded the following counts at level 10. The last
column counts changes with at least one inactive owner carrying a
nonzero pending balance. A retirement at the final common boundary
correctly has none.

| Motion | Intervals | Births | Retirements | Cell commits | Changes with pending gas |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fixed control | 1024 | 0 | 0 | 18432 | 0 |
| Departure | 1024 | 20 | 0 | 18432 | 12 |
| Arrival | 1024 | 0 | 20 | 18432 | 0 |
| Through alignment | 1024 | 20 | 20 | 18432 | 12 |
| Sheared layer | 1024 | 18 | 18 | 18432 | 18 |
| Between clock ticks | 1027 | 20 | 20 | 18459 | 24 |

The last case also had 24 such changes on each of levels 8 and 9.
The shared clock would commit 27 × 1027 = 27729 cell states on level 10.
All face sweeps and the global magnetic correction still run at each
guard. Fewer commits alone do not establish a speedup.

Across all three levels and both builds the largest primitive error
was 7.994e−15, the geometric conservation residual reached 2.274e−15
and the replay of gas transfers differed by at most 8.140e−18 in box
units. The final linear cell least-squares divergence was zero. Both
the arithmetic and limited face sums divided by cell volume reached
5.638e−16. The largest cross-machine endpoint difference including
these diagnostics was 7.518e−16. The strict nonzero test counted
different numbers of tiny balances on the fixed control. All birth,
retirement, mixed-face, commit and changing-contact counts agreed.

## Reproducing the checks

Run `python3 -B benchmarks/m4/topology-clocks/verify_archive.py` from the
repository root. Each [source packet](../../../tests/reference/m4_topology_clocks/)
contains workflow IDs, hashes, exit records and compressed stdout and
stderr from the physical trials. The packet preserves the summaries
from the online gas replay, the two refinement comparisons and the
final cell values. Individual substep ledgers are consumed during each
trial. Rerun the example to inspect those ledgers.

On c5ed453313 REANA ran the locked workspace with test optimization
level 1, debug assertions and overflow checks enabled. All 875 enabled
tests passed in 70 targets. The same 873 passing and ten ignored tests
as the preceding CI run were present, plus two new tests. The ten
ignored motion regressions then passed in separate release workflows.
A separate restart check passed with the default debug profile.
