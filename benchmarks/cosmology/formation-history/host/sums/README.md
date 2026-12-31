# Exact restart of the redshift-one halo on 8 and 16 ranks

30 December 2026 UTC · [Protocol](PROTOCOL.md) · [Four workflows](runs.json) · [Comparison](results.json) · [Audit](compare.py)

**The full checkpoint and all 20 physical table and provenance files
match byte for byte.** The new build repeated the [original experiment](../README.md#redshift-one--16239-myr)
with 64³ gas cells and 64³ dark particles from a = 0.5 to 0.501.
One history used 16 ranks throughout. The other stopped on eight ranks
at a = 0.5005 and continued on 16. The common history samples at steps
zero and two agree after removing elapsed time. Only the split history
contains the extra sample at the seeding boundary.

| Final cumulative quantity, box energy units | Earlier 16 | Earlier 8 → 16 | New, both histories |
| --- | ---: | ---: | ---: |
| Cooling | 10550482.545346413 | 10550482.545346407 | 10550482.545346418 |
| Scaled thermal work | −2645543.179294033 | −2645543.179294032 | −2645543.179294035 |

The [smaller independent comparison](../../../source-restart/budgets/README.md)
used the same executable from `6ac404a03`. Each cell contributes to the
exact global sums before the single rounding to binary64. The table
records box energies in units of 10¹⁰ M☉/h × (km/s)². The final native
checkpoint has SHA-256
`d861ca45bf3f7d22efdb360392cf52bf97e1d3a001ebd70acf4b4920ec44a878`.

Compared with the earlier build, the initial checkpoint is identical.
The clock choices, catalogues and final native gas and dark rows agree.
Only the two cumulative values above changed in the source ledger.
Their changes affect the checkpoint header and page digests. Both
new histories retain 1,244 of 1,265 original dark members. The final
group has 1,285 dark particles, 735 cells, one inactive black hole and
no stars. The largest relative baryon error is 4.04 × 10⁻¹⁴.
The earlier strict failure remains recorded. A checkpoint that already
contains rounded sums retains that history.

These are two short gas steps using the same final writer layout. All
four REANA workflows used a single node. Although they requested one
CPU per rank, each reported `nproc = 1`. No speedup follows from them.
The [dense 16³ case](../../../source-restart/budgets/README.md)
separately checks 8,192 births. This 64³ case has none.

## Reproduce the measurement

Run the small receipt and table audit from the repository root.

```sh
d=benchmarks/cosmology/formation-history/host
python3 -B "$d/sums/compare.py"
```

For a complete reduction, stage a separate REANA analysis job with the
same repository layout. Supply `state.zip` from each workflow in
[runs.json](runs.json) under `$archive/CASE/` for `transfer`, `prefix`,
`adaptive` and `resume`. Use Python 3.12. The reader checks the ZIP and
each member's digest before reconstructing the haloes, energy budgets
and native rows.

```sh
python3 -B "$d/sums/compare.py" "$archive" > replay.json
cmp replay.json "$d/sums/results.json"
```

For a fresh physics run use the [original MPI recipe](../REPLAY.md#rebuild-and-run-on-reana)
with solver source `6ac404a03`, the four cases above and the
[registered dependencies](PROTOCOL.md). Use one verified executable
for the whole experiment.
