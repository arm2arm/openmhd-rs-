# All-owner support check at frame zero

Registered 27 December 2026 after the [spatial review](SPATIAL_REVIEW.md).
The 104 failures in the original [pilot](RESOLUTION.md) counted only
stencils with a nonzero potential somewhere. A production operator and
its transpose need a map for every real cell. Test the O1 capacity on
the actual 5× sites, independent of the field and the fitting code.

For each of the two sealed starts rebuild the original fixed geometry,
without a step or a write to the snapshot. Enumerate the target, its
face neighbours and their face neighbours, omitting every physical wall.
Use a set of real owners, with no pruning until both rings are complete.
Count all distinct real centroids within Euclidean distance 4 V^(1/3) of
the target volume centroid. Report total, minimum, median, maximum and
the number exceeding 256 by disc and initial metal-free gas. Separately
identify the subset of overfull lists containing any nonzero 125 pc
potential. Compare that number with the pilot count of 104. Check stable
cell identifiers and the matched order of all per-owner counts.

Report targets touching opposite walls. The maximum distance from a site
to its vertices is a lower bound for cell diameter, and twice this reach
is an upper bound. Report certain violations and undecided cases at the
8h diameter limit separately. Do not equate an upper bound above 8h
with a proven failure. Count failed inversions in the fresh linear
divergence estimator on this mesh and reject any such case. The legacy
hydro fallback remains unchanged.

A single overfull list suffices for rejection on these sites. The 4/6h
and 6/8h searches include every earlier owner, so neither larger support
can remove a known capacity violation. No truncation or zero-field
exception is permitted. A survey without definite failures would still
require condition, fit, exact diameter and adjoint checks. This audit
cannot validate a production geometry.

Require independent Cartesian 4³ and stage-zero identity controls and
the existing spatial controls on REANA first. Then run one workflow per
feedback mode with 16 CPUs and 16 GiB, single-threaded native libraries.
Use the same original driver and archive comparisons as the first pilot.

### Resource amendment before retry

The twelve independent controls passed. REANA reported both
`oc3-magsupp4b18e75-{thermal,kinetic}.1` workflows running for over
14 minutes but neither had produced even the executable unpacked by
the first shell command. Both workspaces still held exactly the input
files and had emitted no step logs. Both were stopped and confirmed
stopped at 09:53 UTC on 27 December 2026. There is no numerical result
from either attempt. REANA does not support a graceful stop.

Run the same two frame-zero workflows with four CPUs and four Rayon
threads each, retaining 16 GiB, single-threaded native libraries and both
original timeouts. Use `support.sh MODE 4`. Demand byte-identical input
checkpoints against the original hydro movies and identical counts in
both cases. Keep both executable digests, the scientific criteria and
the prohibition on evolution unchanged.

## Result on the sealed 5× pair

**Both starts fail the required capacity check.** All overfull supports
belong to atmospheric cells. The counts include the central owner itself.
The [thermal](support/thermal.log) and [kinetic](support/kinetic.log)
frames give the same ordered counts across 227,521 owners, SHA-256
`451a411610df360153c63b5305b49790456021568ff41188b5356317f0333c73`.
The 104 failures in the earlier sample are reproduced. The remaining
76 are in stencils with zero potential at every sampled point.

<!-- replay: python3 support_report.py -->

| Gas | Cells | Minimum | Median | Maximum | Above 256 |
|:---|---:|---:|---:|---:|---:|
| disc | 100000 | 30 | 58 | 203 | 0 |
| ambient | 127521 | 18 | 70 | 935 | 180 |

Overfull supports per galaxy total 180, including 104 in the original active sample.
The audit found 0 singular gradients, 0 opposite-wall cells, 0 definite diameter failures and 437 unresolved diameters.

The original snapshots matched their movie hashes and were unchanged
after the audit. REANA workflows `oc3-magsup4c4b18e75-{thermal,kinetic}.1`
both returned status 1 from the geometric check. The audit used source
`4b18e752`, [twelve controls](support/controls.json), and the [runner](support.sh)
at `b7718f3c`. Both [receipts](support/) report x86_64. The memory
cgroup shows 16 GiB. The CPU cgroup reported `max 100000` and the script
used four Rayon threads.

The smallest permitted stencil already exceeds the limit, so widening
the search cannot rescue these sites. A change of gauge or seed profile
leaves this count unchanged. A new gas mesh must address both the
atmospheric transition and the [disc resolution](PATCH.md). It would
need new matched hydrodynamic controls. Truncating the lists, skipping
ambient cells or raising the limit would change the registered method.
The diameter bounds do not decide the remaining 437 cells.
