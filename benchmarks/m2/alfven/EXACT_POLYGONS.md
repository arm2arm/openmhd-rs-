# Exact polygon predicates in the 3D geometry reference

15 December 2026 UTC. This changes the Python independent reader only.
The shared Voronoi surface, halfspace, orientation, connectivity and
Euler checks remain required. No Rust simulation, original campaign
source, replay receipt, checkpoint or acceptance rule changes.

## Predicate

Write each candidate vertex as `u / (d_u L)`, where the cell scale L
and every denominator are positive. Choose the same two projected axes
as the original rational hull. Multiplying the 2D cross product at u
by the positive factor `d_u² d_v d_w L²` leaves its sign unchanged.
The resulting integer vectors are `v d_u − u d_v` and `w d_u − u d_w`.
Use the same numerators in the separate 3D cross product dotted with
the outward normal. Keep rational sorting, removal of collinear points
and the original cyclic orientation. Standalone callers can derive a
common denominator within each vertex using the least common multiple.

## Checks and timing

Source `791128ded163f2291c1d07754dcefb940ff3d310`. The three suites in
job 3178 passed 4, 4 and 22 tests respectively. Run from the project root.

```sh
for suite in test_geometry3_exact_polygon test_geometry3_reference_edges test_galaxy_geometry3_general
do
    python3 -B -m unittest discover -s scripts -p "$suite.py" -v || exit 1
done
```

The new controls compare with the prior rational formula on skew planes
and every projection axis, including opposite normals, tiny turns,
collinearity and duplicate indices. The cube test includes a rejected
nonpositive homogeneous scale.

The offline timing used the already verified W44 travelling wave,
boost 1, 256 accepted intervals in job 2984. Replay job 3179 used
one task, eight bound cores, 24 GiB and one thread per numerical
library. It verified the saved plan, parent chain, native result,
checkpoint, capture and prior review. It read the original stream
through the frozen W44 reader, substituting only the two functions
`polygon` and `certified_surface` and the standard-library `lcm` import.
The elapsed timer surrounded `measure` including input streaming.
All returned scientific fields matched the original report exactly.

| Eight-worker review | Wall time |
| --- | ---: |
| Historical reference | 902.214 s |
| Integer orientations | 846.904 s |

This single comparison saved 55.310 seconds (6.13%). Shared node
load varied. It cannot establish a typical speedup. The live chain
keeps its pinned reader. The raw stream remains on the cluster.

| SHA-256 identity | Value |
| --- | --- |
| Original verified receipt | `d69ff589204e680cc211551cf97d4045bcfffa5b547d4a2a2220f4becfe20a98` |
| Original geometry module | `06fe8035a84056bb3bcea4fdfff368c1e133607727e2904a3e0d71b209fc2ce7` |
| Measured geometry module | `4ae0f1cccdc59c8a9155d489fbfff6ccdea84a029445ec12390a6e237372a8ee` |
| Both scientific results | `01a57cce2bab5966be06755d92df3a3a023e9a213495d48863b7cc137c0f3407` |
| Timing log | `77f96796bb86a3084c43c23e4ed4ac3139ba233de3b12859f619f50deae6b886` |

For the comparison serialize the returned dictionary with Python
`json.dumps(data, sort_keys=True, allow_nan=False).encode()`. In
the original review exclude only the wrapper fields `schema`,
`passed`, `whole_C02`, `case`, `workflow`, `raw_sha256`,
`review_seconds`, `input_plan_sha256` and `parent_review_sha256`.
The original receipt pins those inputs independently.
