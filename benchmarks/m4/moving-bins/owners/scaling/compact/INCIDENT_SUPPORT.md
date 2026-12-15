# Incident vertex supports on individual timesteps

On a two-node run with four MPI ranks, the busiest rank evaluated
35.61% fewer polygon derivatives for the irregular gas and 50.39%
fewer for the travelling wave. Each of the 16 ticks matched the serial
history, including the native file digest. A checkpoint with 32 pending
cell updates moved from two ranks to four and reached the same final bytes.

## What moves to the owning rank

Use `MovingSteps3::distribute_incident_supports` on top of the
[incident volume solve](DYADIC.md). During a mixed tick on the
topological stencil, a rank retains the exact bisectors at a polygon
vertex if it owns either cell adjacent to the face. The irregular
builder skips the remote support lists while charging the original
predicate budget. A Cartesian product skips the remote corner lists.
Neither path changes the clipping proof, positive face orientation,
ordering, scalar face speed or cell centroid rate.

The stored face ordinals must match the independent flux route. Indexed
paths compare each retained support in the continuous periodic lift
with its full parent. Polygon area, centroid and covariance derivatives
use the original arithmetic on that subset. Wrong epochs and remote
face requests fail. The ranks agree on errors before exchanging sweep
data. Rebuild the subset after migration or a native restart.

The calculation retains complete cell and face metrics, polygons, the site
directory, common parent and rollback image. At a synchronized close,
on wider stencils or with a potential Fourier solve, the full support
catalogue remains available. The face-incidence guard stays in force
throughout each mixed window.

## Paired Slurm runs

The [periodic fixtures](../../geometry/opening/COMPACT.md#tests) use
binary64 code units, γ = 5/3 and unit permeability. The 64-cell gas uses
Lloyd correction with fluid motion. The 8³ switching Alfvén wave uses
prescribed motion. Each pair ran in one allocation with two MPI ranks
per node, two Rayon workers per rank and one BLAS thread. Both variants
used incident volume sweeps. The launch order reversed between cases.

| Measurement over 16 ticks | Irregular gas | Travelling wave |
| --- | ---: | ---: |
| Full derivative count per rank | 8,592 | 24,576 |
| Largest rank count with incident supports | 5,532 | 12,192 |
| Largest rank count of stored vertex records | 28,788 | 48,768 |
| Largest rank count of stored bisectors | 86,364 | 341,376 |
| Full advance, slowest rank | 19.554 s | 2.651 s |
| Incident advance, slowest rank | 19.320 s | 2.594 s |
| Full wall time | 24.307 s | 5.772 s |
| Incident wall time | 23.900 s | 5.778 s |
| Full received bytes | 13,689,316 | 146,174,196 |
| Incident received bytes | 13,689,316 | 146,174,196 |
| Maximum relative volume defect | 2.5611e−15 | 3.7730e−15 |
| Maximum reported conservation error | 4.4409e−16 | 6.2240e−15 |
| Maximum projection residual | 8.2078e−12 | 9.9832e−12 |

Counts sum the retained records at 12 mixed stages and four complete
closes. They do not measure peak process memory. The clocks include a
single pair per case. Received byte counts are unchanged. Keep the path opt-in pending repeated larger runs.
At the four wave closes all ranks reproduced the serial digests of
linear least-squares cell divergence, face means and limited face
reconstruction. Their largest absolute values were 0.0686252,
0.0686122 and 0.160440, respectively, rounded to six significant digits.
The independent physical accuracy gates in M2 remain open.

## Evidence and reproduction

Slurm build 4502 used solver `b67b59d9ca78d0e652088079f446a4f02f618a81`.
The first comparison stopped in the Python inventory selector. Its
outputs are excluded. The [corrected runner](dyadic.py) at
`3e522f8209db7dc69c356de6fff8e61b44fb62e6` used the same executable in
a fresh directory. Jobs 4522–4523 supplied the serial files, 4524–4525
ran the two pairs, and 4526–4527 wrote and resumed the pending file.
Job 4528 reread all native files and rank logs before exporting the
[anonymized traces](../../../../../../tests/reference/m3_incident_supports/b67b59d9ca/runs.json.gz)
and [summary](../../../../../../tests/reference/m3_incident_supports/b67b59d9ca/summary.json).
Job 4538 passed 66 archive tests including the six support tests.

Replay the archive from the repository root with

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_incident_support.py -v
```

For a fresh comparison, follow the [build and launcher instructions](DYADIC.md#evidence-and-replay).
Keep `--local-sweeps` in both MPI invocations. Add `--incident-supports`
immediately after it for the restricted run. Use the solver revision above
and the corrected runner for the Slurm pair. The [raw log verifier](review_dyadic.py)
selects the campaign from the staged revision and checks both parents
before comparing the restart.
