# M5 scientific release decision

26 December 2026 UTC · [m5-science-v1](https://github.com/arm2arm/openmhd-rs-/tree/m5-science-v1) · [Scientific report and reproduction commands](../benchmarks/m5/README.md) · [Methods and limitations](CORE_SOLVER_LIMITS.md)

The owner-delegated Codex coordinator accepts M5 for the documented M0–M5
source and validation evidence. All eleven core benchmark families have
public configurations, quantitative comparisons and repeatable reports.
The individual decisions and their limits stand. A checklist closure does
not extend the 2.5D reference to general 3D motion, certify all divergence
operators or qualify a production galaxy, disc or cosmology calculation.

## Artifact verified

| Identity | Value |
| --- | --- |
| Annotated tag object | `1a05b335e4277f9cbb14215e52cf6c25fc5beaad` |
| Commit on main | [`2c8be87f087f11002d9057f60e3e26d896eb662f`](https://github.com/arm2arm/openmhd-rs-/commit/2c8be87f087f11002d9057f60e3e26d896eb662f) |
| Git tree | `00d889dbcb031f152873f014be6c9e83d8c13cb4` |
| Manifest SHA-256 | `1231edcc00f27dcd2cd0e082d76770b5ccc52a9e246e641f6035214ab0f9a229` |
| Unprefixed Git tar export | 15,755 files, 4,601,133,283 bytes of file content |
| Reviewed pins | [104 files](../benchmarks/m5/notices.sha256), including the four active lockfiles and 131 distinct registry packages |

The [candidate](https://github.com/arm2arm/openmhd-rs-/pull/462), merge
and remote tag resolve to identical trees. A separate Codex AI reviewer
reproduced the final candidate `df9c0247` from its extracted archive,
independently matched the manifest, notices and exclusions, and confirmed
the corrected C03 units, divergence definitions and M4 pilot disclosures.
The reviewer supported release subject to CI and verification of the tag.
This was AI review. There was no independent human peer review.

The coordinator repeated the export audit, recursive payload inspection and
offline replay after merging, compared the remote tag object and peeled commit,
and verified the tag's export against the merge manifest. The scan inspected
151,714 streams including 2,580 tar and 600 ZIP containers. The 44 original
receipts containing native executables remain in Git and are excluded from
the source archive. The [MIT grant](../LICENSE), [third-party notices](../THIRD_PARTY.md),
Athena++ license, backend supplements and [citation](../CITATION.cff) are
present. There is no binary, installer, vendored dependency or runtime release.

## Reproduction results

[Linux CI](https://github.com/arm2arm/openmhd-rs-/actions/runs/51937020897)
passed all jobs. The 120 general and ten machine-specific replays passed with
no skips. Locally, 148 table commands agreed, 32 CI helper tests passed, and
the Rust workspace passed 1,374 tests with 32 ignored. Formatting and strict
Clippy passed. [Scheduled tests](M5_GEOMETRY_RELEASE.md) cover ten of the
ignored geometry tests.

The Mac also ran the broader development archive suite. The independent
dense fit for `transport-mixed-8` took 73 iterations against the 72 in
the trace, including with one Accelerate thread. The other 119 general
checks passed. The [unchanged check](../benchmarks/m4/adaptation/volume/grid/check_grid.py)
passed under the pinned Linux configuration. The [summation experiment](#why-one-extra-iteration)
below isolates the sensitivity. The portable scientific report reproduced on both
platforms. The release preserves the [reported failures](../benchmarks/m5/README.md#limits-on-a-magnetic-interpretation)
and sets no new physical tolerance.

## Why one extra iteration?

Post-release measurement on 26 December 2026. The first edit of the
`grid-mixed-8` Slurm record is checked in the rest frame under the name
`transport-mixed-8`. The [dense reference](../benchmarks/m4/adaptation/volume/remap/frozen.py)
fits 65 rows to 512 node masses. It stops when the maximum of
`abs(col / target − 1)` is at most 10⁻¹². The replay also requires the
iteration count to match the trace exactly.

At iteration 72, node 367 (zero based) set the maximum in each run on
the ARM Mac. Changing either of the two matrix products to an explicit
sum over its contracted dimension moved the result across the threshold.
The input, target, binary64 precision and iteration formula stayed fixed.

| Evaluation | Residual at 72 | First iteration below the limit |
| --- | ---: | ---: |
| Archived model | 9.998668559774160e−13 | 72 |
| Both matrix products with Accelerate | 1.000088900582341e−12 | 73 |
| Explicit row sum | 9.998668559774160e−13 | 72 |
| Explicit column sum | 9.998668559774160e−13 | 72 |

The gap is 2.22 × 10⁻¹⁶ in the ratio. Rounding in the reductions is
sufficient to explain the extra iteration. The experiment does not identify
the specific instruction or kernel responsible. The original Mac replay
still fails its exact-count check. The archived simulation, release tag,
checker and tolerance are unchanged.

To repeat the diagnostic, run the following Python in
[`benchmarks/m4/adaptation/volume/grid`](../benchmarks/m4/adaptation/volume/grid).
The measurement used Python 3.12.13, NumPy 2.5.5, SciPy 1.18.1 and one
Accelerate thread. It continues through iteration 73 to show the values
on both sides of the stopping point. This code only reads the archive.

```python
from check_grid import read
from measure_grid import Mesh, read_frame, values
from frozen import normalized
import numpy as np

raw = read()["grid-mixed-8", "slurm"].decode("ascii").splitlines()
rows, mesh = iter(raw), Mesh(8)
values(rows, "GRID", 10)
start = read_frame(mesh, rows, "START", 0, 64)[0]
values(rows, "GRID", 10)
edit = read_frame(mesh, rows, "EDIT", 0, 65)[0]
model = [s for s in raw if s.startswith("MODEL ")][1]
print("Archived iteration and residual", model.split()[-2:])
v, m = edit["rows"], edit["gas"][:, 8]
target = start["gas"][:, 8] @ normalized(start["rows"], np.ones(512))
for method in ("matrix", "row sum", "column sum"):
    b = np.ones(512)
    for i in range(74):
        row = np.sum(v * b, axis=1) if method == "row sum" else v @ b
        r = m / row
        col = b * (np.sum(r[:, None] * v, axis=0) if method == "column sum" else r @ v)
        error = abs(col / target - 1)
        if i >= 71:
            print(method, i, error.argmax(), "%.16e" % error.max())
        b = b * (target / col)
        b /= b.max()
```
