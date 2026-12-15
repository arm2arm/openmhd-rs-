# Which face moments does a moving MPI rank need?

The opt-in `--incident-supports` route now selects the surface covariance
tensors used by the quadratic magnetic operator. On the 8³ wave the
largest rank total fell from 24,576 to 22,020 tensors over 16 ticks.
All ranks still needed every tensor on 64 irregular cells. The complete
validated geometry remains present. Keep the path optional.

## Support and arithmetic

On a mixed step, retain every face incident on an owned cell. The
geometric derivative uses this set. A second set is needed to assemble
the transpose of the screened curl. A face away from the rank can still
contribute to an owned column when the fit at either endpoint reads
an owned potential. Take both sets in original face order. Off-rank
self images cancel. A trace or limiter may require another fit without
requiring an integral on any of its faces.

The [operator](../../../../../../crates/mhd-vector-pot/src/operators3/shared_face/local.rs)
checks the independently routed incident ordinals and maps the selected
moments back to canonical faces. A missing moment fails lookup.
The [matrix test](../../../../../../crates/mhd-vector-pot/src/moving3/projection.rs)
uses complete interpolation weights as an independent reference, with
shuffled sites and empty, partial and complete ownership. It checks
field bits, rows, columns, diagonal and invalid routes. The synchronized
close, Fourier eligibility check and dense methods keep their full
catalogues. The control uses `--local-sweeps` alone. The comparison
includes the [incident derivative change](INCIDENT_SUPPORT.md) as well.

## Two-node measurements

Both [periodic fixtures](../../geometry/opening/COMPACT.md#tests) use
binary64 code units, γ = 5/3 and unit permeability. Each comparison
used four MPI ranks, two per node, with two Rayon workers per rank
and one BLAS thread. Launch order reversed between cases. Each run
has twelve mixed ticks and four common closes.

| Quantity | 64-cell Lloyd gas | 8³ switching Alfvén wave |
| --- | ---: | ---: |
| Complete tensor count per rank over 16 ticks | 8,592 | 24,576 |
| Largest selected count over 16 ticks | 8,592 | 22,020 |
| Largest total for transpose alone | 4,464 | 10,392 |
| Largest sum of tensor and index bytes, complete → selected | 618,624 → 618,624 | 1,769,472 → 1,712,448 |
| Largest tensor and index payload at one tick, bytes | 38,664 → 38,664 | 110,592 → 116,480 |
| Slowest rank advance, control → selected, seconds | 19.428 → 19.779 | 2.852 → 2.802 |
| Received bytes, identical for both modes | 13,689,316 | 146,174,196 |

For each rank and tick multiply the retained count by 72 bytes for nine
binary64 values. Add eight bytes per ordinal when the list is shorter
than the full catalogue. The count excludes allocation overhead, scratch
buffers and the original geometry. Maximum sums and single-tick peaks
answer different questions. On the wave the largest byte sum fell 3.22%
but one mixed tick used 5.32% more bytes than dense storage. One timing
pair per problem cannot establish a speedup.

At each tick the native digest and diagnostics matched the serial run.
The wave comparison checks all four synchronized sets of cell
least-squares, face-mean and limited-face divergence diagnostics. A
checkpoint with 32 pending gas updates on two ranks continued on four
ranks to the serial file. The eight saved files also matched their
counterparts in the earlier support study outside the source and
executable fingerprints and two enclosing SHA-256 checksums. The
comparison verified both checksums and the executable digest before
comparing the other bytes. Normal restart still requires matching
fingerprints.

## Reproduction and limits

The [archived rank records](../../../../../../tests/reference/m3_moment_faces/6849bed388/runs.json.gz)
and [summary](../../../../../../tests/reference/m3_moment_faces/6849bed388/summary.json) use
solver `6849bed3884c55826eec441c683dd15043e58b6a` and
runner `2305a3a6dc4c8cb3ba1506a90793fc828a0d8458`. The first
preflight stopped on an invalid Cargo filter list and the second on
archive owner and permission differences. Neither released a case.
Job 4598 checked the 413 extracted files against the archive, verified
the release binary from 4582 and passed all 198 vector-potential tests.
Jobs 4599–4600 produced the serial references, 4601–4602 the paired
comparisons and 4603–4604 the pending file and restart. Job 4605 reread
the native files and logs. Job 4632 passed 80 tests across twelve
geometry and clock replay suites after integrating the 16³ runner.

Replay from the repository root with

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_moment_faces.py -v
```

For new solver runs use the [build and launcher instructions](DYADIC.md#evidence-and-replay).
Use `--local-sweeps` for both MPI variants and append `--incident-supports`
for the selected operator. On a shared cluster, `submit_dyadic.py BUILD_JOB_ID --one-pair`
runs the serial jobs together and then admits one two-node allocation
at a time. The ledger records the scientific parents separately from
these scheduling dependencies.

Next measure alternatives to the ordinal array, distribute the underlying
geometry and site search, and remove the replicated synchronized and
rollback state. Repeat strong and weak scaling after these changes.
