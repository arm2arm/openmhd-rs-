# Moving Voronoi clipping on MPI cell owners

14 December 2026 UTC · [Plan](PLAN.md) · [Indexed test](INDEXED.md) · [Run records](../../../../../tests/reference/m3_moving_owners/c828e21ce1/checks.json)

The 64-cell irregular Lloyd run took **99.60 s** on four ranks across
two nnewl2 nodes. Repeating the full clip on every rank took 124.28 s.
The serial run took 222.93 s. Both MPI methods reproduced all 16 serial
ticks. A checkpoint with 32 waiting cells on two ranks resumed on four
ranks and produced the same final file. Each method ran once. These
short, fixed-incidence experiments leave the general M3 gate open.

## Ownership and the geometry exchange

The [moving driver](../../../../../apps/openmhd-mpi/examples/moving-owners-mpi.rs)
uses `--clip` with the `assembly` policy. It calls
[`distribute_clipped`](../../../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/owned.rs).
The [Peano–Hilbert cut](../balance/README.md) charges 2ᵇ scheduled
commits per cell in bin b. It checks at the start of each synchronized
window, here ticks 1, 5, 9 and 13. After startup, it tries another cut
only above 115% of mean work and keeps it only if the peak falls. The
example charges zero for changing owners at synchronization. The
[alternative forecast](../projection/assembly/work/README.md) also
counts magnetic predictions and is separate from this comparison.

On the 8³ switching wave, 320 of 512 cells changed logical owner at
tick 9. Predicted peak commits fell from 384 to 192. Neither gas run
recut. Irregular gas took exactly 24 commits per rank per window, yet
the four ranks clipped 12, 12, 16 and 24 cells per drift. Balancing
commits alone leaves a factor of two between the lightest and
heaviest clip counts. Each shared face has a separate sweep owner.

* At each mixed tick, including synchronization, the persistent cell
  owner [clips the periodic cell](../../../../../crates/moving-mesh/src/three_d/oracle/certified.rs)
  against its complete candidate set and checks vertex signs. The
  packet identifies the epoch and owner. It keeps all touching
  bisectors, including contacts of zero area, and the original plane
  triples for each polygon vertex. Six self planes are implicit.
* Ranks exchange sealed records in groups of at most 512 cells. Each
  rank reconstructs vertices by exact intersection and checks opposite
  polygons, incidence, moments and closure. The serial predicate
  budget includes the checks already done at the owner. Counts of
  candidate planes and retained planes below include the six self
  planes per cell.
* Cartesian product meshes take the existing fast path. For irregular
  cells the full support, geometry catalogue, synchronized parent and
  several operators remain on every rank. MPI runs on the calling
  thread and the rank team performs the local CPU work. Defaults,
  periodic search limits and native restart format are
  unchanged.

## Measurements

Wall time includes launch and output. Advance, opening, geometry and
tessellation are maxima across ranks of each rank's summed times.
Opening includes motion selection, schedule setup and smooth-path
checks. Geometry includes tessellation. Peak memory is the largest
per-rank VmHWM. Payload sums nonlocal bytes received by the instrumented
MPI exchanges during advance. The counters exclude MPI protocol costs
and agreement operations. Each MPI run below used four ranks with two
workers per rank unless indicated. Times are seconds.

| Job | Irregular case | Wall | Advance | Opening | Geometry | Tessellation | Advance MiB | Peak MiB |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2274 | Serial | 222.93 | 217.39 | — | — | — | — | 30.86 |
| 2272 | Replicated clipping | 124.28 | 116.58 | 74.92 | 41.52 | 41.08 | 5.32 | 193.03 |
| 2273 | Owner clipping | 99.60 | 91.98 | 74.79 | 17.06 | 16.61 | 9.92 | 191.00 |
| 2275 | First two ticks, 2 × 1 | 48.24 | 41.11 | 34.77 | 6.33 | 6.23 | 0.49 | 169.27 |
| 2276 | Remaining 14 ticks | 123.92 | 71.12 | 55.86 | 15.15 | 14.75 | 8.58 | 194.70 |

The 1,024 cell clips retained 23,328 of 1,768,448 candidate planes
(1.32%). Tessellation time fell by 59.6% and wall time by 19.9%.
Certificates cost 4,821,120 extra bytes across the four ranks. Total
received payload including checkpoint work grew from 6.70 to 11.30 MiB.
Window opening consumed 81.3% of the measured advance. Isolate the
Lloyd prediction, smooth-path proof and restaging before changing the
load model. Peak memory still far exceeds serial. Concurrent runs shared
the nodes' memory and network resources.

The two Cartesian controls sent zero clipping packets. The switching
wave (2270) took 6.27, 6.22 and 5.77 s in serial, assembly and clipping
mode. Plane-constrained Lloyd gas (2271) took 4.67, 5.57 and 5.17 s.
Each MPI pair had identical advance payloads, 128.23 MiB for the wave
and 30.25 MiB for gas. The single samples do not establish a timing
benefit on product meshes.

### Independent indexed geometry

The [indexed driver](../../../../../apps/openmhd-mpi/examples/indexed-clip.rs)
built an 8 × 8 × 9 jittered periodic mesh with nonzero windings. Jobs
2278 and 2279 matched the full geometry and support fingerprint for 576
cells in two tiles, 4,592 faces, 18,051,693 charged predicates and a
reported volume defect of zero. The measured construction took 5.486 s
in serial and 1.416 s on 4 × 2, including the weighted MPI cut. The
ranks clipped 108, 108, 144 and 216 cells, retained 12,640 of 45,822
candidate planes and received 2,578,176 bytes in aggregate.
This comparison covers geometry alone.

## Validation and replay

The [fixtures](../../../../../crates/mhd-vector-pot/examples/moving_bins/fixture.rs)
use the [mixed midpoint method](../../METHOD.md) in a periodic unit
cube with binary64 code units, γ = 5/3, unit magnetic permeability and
gravity off. The irregular case starts from a jittered 4³ lattice with
mean field (0.125, −0.0625, 0.25), one fluid Lloyd iteration and a
correction capped at 0.1 times sound speed. Four two-bin windows reach
2⁻¹⁹ in that case and 1/512 in both 8³ controls. Density and pressure
stayed positive with no rejected trials. Across all three serial traces,
the maximum relative geometric volume defect was 4.36e-14 or less,
absolute budget component at most 6.23e-15 and projection residual
at most 9.99e-12. The limits were 1e-12, 1e-10 and 1e-9. These
measurements do not qualify magnetic divergence, topology changes or
large-mesh scaling.

1. Job 2266 passed 926 locked workspace tests at `166e1e8cbd` with
   Rust 1.85.1 and 10 ignored. Job 2267 built `c828e21ce1` with Rust
   1.97.1 and Open MPI 5.0.10. It passed 173 release vector-potential
   tests, 26 MPI tests, two certificate tests and strict MPI Clippy.
   Job 2277 built and linted the indexed driver at `01ed47d68a`
   with `large-geometry-budget`.
2. Jobs 2268 and 2269 corrupted one recipient's packet on four
   ranks using direct and relayed projection modes. Every rank
   rejected the attempt. Retrying recovered the serial checkpoint.
   Job 2280 compared the four 11,342-byte irregular final files with
   `cmp`. All matched. The pending file contained 180,726 bytes.
3. Job 2284 [compared the three endpoints](../../../../../tests/reference/m3_moving_owners/c828e21ce1/images.json)
   with the [earlier assembly build](../projection/assembly/README.md).
   The [comparison](../projection/metric/images.py) first validates the
   complete digests. It omits only source and binary identifiers and
   their enclosing checksums. Every remaining byte matched. Native
   loading still requires the matching build.
4. To repeat the moving runs, use the [same staging procedure](../projection/metric/README.md#checks-and-reproduction)
   and [run.py](run.py) from `6538b1c3b0`. Run `wave` and `gas`
   independently on 4 × 2, then `serial` on one core, `assembly` and
   `clip` on 4 × 2 and `prefix` on 2 × 1. After the prefix passes,
   use `restart wave-PREFIX_JOB_ID` on 4 × 2. Split ranks evenly across
   two nodes, bind cores and keep external libraries single threaded.
   Save the Slurm CPU allocations as `placement-JOB_ID.txt`. The
   [replay](replay.py) replaces hosts with ordinals, verifies the
   bindings and checks all clocks, ledgers, placements, work and bytes.

### Integration with the prediction forecast

[Jobs 2281, 2282 and 2286](../../../../../tests/reference/m3_moving_owners/c828e21ce1/integration.json)
checked the combined source at `28cb019d72`. The workspace passed
930 tests with 10 ignored. The release runs passed 176 vector-potential
tests, 26 MPI tests and two geometry tests. The 8³ switching wave
matched the serial tick trace and final native file on four ranks of
two workers in all three modes. At tick 9 the original forecast and
owner clipping each changed 320 owners. The prediction forecast kept
the initial cut. Its peak was 1,096 units for a mean of 960, or 14.17%
above average. The trigger is strictly greater than 15%.

The integration record stores the rank-zero `PLAN` rows in order.
Each row gives the window index, total, local and peak forecast,
previous and trial peaks, proposed changes, maximum changes on one
sender or receiver, and adopted changes. Zero denotes an absent peak.

Job 2287 passed 34 archive tests, including nine for geometry. Replay
the saved results from the repository root with Python 3.11 or later.

```sh
python3 -B benchmarks/m4/moving-bins/owners/geometry/test_geometry.py -v
python3 -B benchmarks/m4/moving-bins/owners/geometry/replay.py tests/reference/m3_moving_owners/c828e21ce1
```
