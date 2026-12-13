# Gas clocks across moving 3D contacts

13 December 2026 UTC. See the [experiment and reproduction commands](README.md)
and [numerical method](../../../docs/NUMERICS.md#local-clocks-through-a-change-of-neighbours).
Every event starts with 27 cells and spans 1/256 in a periodic unit box.
The adaptive continuation adds another interval of the same duration.
The two machines use independent builds of the locked Rust 1.85.1 tree.
Newton runs use nnewl2 Slurm allocations of 48 cores with up to six
concurrent processes of eight Rayon threads each. REANA uses one workflow
per case, four threads and 5 GiB per evolution. Each process owns the whole
mesh. These runs measure numerical consistency across changes of neighbours.
They do not measure MPI scaling.

## Combined result

[Revision e8193869e1](../../../tests/reference/m4_topology_clocks/e8193869e1/checks.json)
passed **24 of 24 cases on each platform**. Newton job 1745 completed
in 12 minutes 51 seconds, including the build and five preflight
tests. REANA repeated all 877 enabled workspace tests on this revision.
The solver source matches 65d8ef1109. The example now checks both
the first midpoint and the first fast-cell close after insertion.

| Comparison across all final cases | Largest difference, rounded up | Limit |
| --- | ---: | ---: |
| Local vs shared clock, including A and cleaning | 1.566e−11 | 1e−8 |
| Primitive fields after undoing the boost | 7.328e−15 | 1e−8 |
| Uniform state | 7.994e−15 | 1e−10 |
| Gas replay in box units | 8.140e−18 | 1e−10 |
| Geometric conservation residual | 3.296e−15 | 1e−12 |
| Endpoint values between platforms, including divergence | 1.367e−15 | Diagnostic |

These are short periodic tests. Repeated nonlinear collapse, fully
distributed event ownership and matched-accuracy speedup remain open.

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

## Nonuniform gas and magnetic field

On [4b3ecb5ffe](../../../tests/reference/m4_topology_clocks/4b3ecb5ffe/checks.json)
both Newton job 1741 and REANA completed 15 of 18 runs. Six were uniform
controls. The table gives upper bounds rounded outwards across both
platforms. The comparisons use absolute differences at each of the 27
owners. The shared-clock comparison includes A and the cleaning scalar.
The last column compares the two finest local resolutions in units of
the original conserved scales.

| Motion | Local vs shared | Reversed boost | Level 9 vs 10 gas |
| --- | ---: | ---: | ---: |
| Between clock ticks | 2.642e−12 | 6.440e−15 | 1.845e−10 |
| Sheared layer | 3.131e−12 | 6.884e−15 | 1.325e−10 |
| Fluid advection | 1.566e−11 | 5.108e−15 | 7.610e−10 |

Across the completed runs the endpoint divergence maxima were
3.769e−5 for the cell linear least-squares operator, 6.663e−5 for the
arithmetic face sum and 1.404e−4 for the limited face sum. These are
independent diagnostics in code units. The magnetic field comes from
the shared-face curl of the potential. Its divergence is not zero
under those other operators.

All three predictive Lloyd runs stopped at a non-simple moving periodic
vertex. This initial grid has moved one generator before applying Lloyd
motion. The remaining intersections can split even though the full
mesh no longer forms a Cartesian product. This rejection motivated the
general polygon derivative below.

## Irregular predictive Lloyd motion

On [af017dc984](../../../tests/reference/m4_topology_clocks/af017dc984/checks.json)
Newton job 1742 and REANA passed nine runs each, including the three
nonuniform cases on a mesh perturbed in all three coordinates. Each
branch recorded six births and seven retirements. The local branches
had six, seven and eight changing contacts with pending gas across
328, 631 and 1237 intervals. The finest local branch committed 20349
cell states versus 33399 on the shared clock.

The maximum paired differences were below 1.398e−12 for the clocks and
7.328e−15 for the boost. On the local rest frame the two successive gas
differences were 4.799e−11 and 1.213e−9. Both cleared the 1e−4
consistency gate, but the finer pair had larger errors. These results
establish short-window consistency only. The final divergence maxima
were 3.769e−5, 6.531e−5 and 1.259e−4 in the same operator order as above.

## Lloyd motion from a partially deformed mesh

[Revision 65d8ef1109](../../../tests/reference/m4_topology_clocks/65d8ef1109/checks.json)
introduced the [polygon derivative](README.md#polygonal-one-sided-derivatives).
The ten raw oriented moments agreed with the Cartesian construction
and with independent one-sided geometry rebuilds on the partially
displaced mesh under their respective bounds. Newton job 1744 and
REANA each passed 12 of 12 cases. The three previously rejected Lloyd
runs completed with unchanged initial positions, velocities, iteration
count and limits.

The local rest frame had 121 face births and 20 retirements at every
level. In each branch, 128 changes had at least one inactive owner with
pending gas. At the finest level, 1090 intervals produced 19026 local
commits versus 29430 shared commits. The largest clock difference was
below 1.218e−11 and the largest reversed boost difference below
5.552e−15. The finest pair differed by at most 2.036e−10 in gas and
5.306e−11 in the magnetic vector. Rest-frame divergence maxima were
3.592e−5, 6.521e−5 and 1.174e−4 respectively for cell least squares,
arithmetic faces and limited faces.

REANA passed 877 enabled workspace tests, all ten separately run
geometry regressions, the debug restart, the MPI build and 25 MPI
tests on this solver. These checks cover compatibility of the existing
MPI path. The changing-contact runs use one shared-memory process each.

## Adaptive restart timing

The [first continuation](../../../tests/reference/m4_topology_clocks/8d042f6fc7/checks.json)
passed the six uniform controls on REANA. Each of the three adaptive
runs completed the contact and insertion, then stopped because the
test expected pending gas one tick too early. The ordinary moving
integrator samples a face at its midpoint and posts its flux when the
fast neighbour closes. Newton job 1743 was withdrawn while pending.
The corrected check requires both the empty first midpoint and the
mixed transfer at the subsequent close. The integrator did not change.

On the corrected continuation, Newton job 1745 and REANA each passed
all three frames. The central split after the event increased the mesh
from 27 to 28 owners. At the first fast-cell close 18 owners carried
pending gas. Each restart reproduced the remaining ticks, the merge
report and the final 27-cell checkpoint byte for byte. At 2H the
maximum local versus shared difference was below 2.628e−12 and the
reversed boost difference was below 5.774e−15. Both copies used the
ordinary local integrator after the split.

The largest individual edit budget residual was 2.603e−16 of the
corresponding gas scale. The split changed integrated magnetic energy
by about +3.330e−8 and removal by −3.311e−8 in code units. Conserving
total energy still allows changes in magnetic and thermal energy when
the field is reconstructed on a new mesh.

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
