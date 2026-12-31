# Common source boundaries in one invocation

**The final checkpoints and all scientific columns agreed. The strict
whole-file comparison failed in both layouts.** The original
[protocol](PROTOCOL.md) required identical box histories. Column 13 of
`history.tsv` records wall seconds since each invocation started. A
restart resets that timer. The [comparison](evidence/comparison.json)
preserves both failures and a separate check of the first twelve columns.
No solver tolerance or registered criterion changed.

[Driver option](../../../../../docs/galaxy/COSMIC_STARS.md#compare-histories-at-common-times) ·
[Builds and controls](evidence/controls.json) · [Analysis receipt](evidence/receipt.json)

## Scope of the checks

On REANA, revision `fba4c68f5` passed formatting, Clippy, release
compilation and MPI linkage checks. Twenty independent controls completed.
Seven positive histories visited 0.0100001, 0.0100002 and 0.0100003 in
exactly three steps on a manufactured 4³ fixture. Thirteen rejection
controls checked malformed and inconsistent schedules. The three invalid
restarts left the output directory unchanged.

| Within each fixed layout | Checkpoint | Sources and births | All 13 box columns | Columns 1–12 |
| --- | --- | --- | --- | --- |
| Serial, shared step | Identical | Identical | Failed | Identical |
| Two MPI ranks, particle blocks and winds | Identical | Identical | Failed | Identical |

In each row, the same executable ran the original three starts, then a
continuous history and a history with one restart. The two-rank wind
table and the radiation receipts were also identical. The additional
dark-block case tested endpoint visits only. The histories remain on
the dark side of the UV switch. This check does not qualify a lit gas
volume or compare the two different gravity layouts with each other.

The [reader](compare.py) verifies the archived byte digests first.
Its supplementary diagnostic removes exactly the last tab and the
wall-clock field from each of four rows, keeping the newline and every
byte of the other fields. All seven original tables are available
beside the [measurements](evidence/comparison.json). For example, the
[continuous serial](evidence/serial-full.tsv) and
[restarted serial](evidence/serial-resume.tsv) histories both record
step three, with elapsed times of 0.1 and 0.0 seconds at printed precision.
Use the full-precision scale factors in the source history for timing
comparisons. The box file prints only six decimal places.

## Reproduce

Use the [UV build procedure](../../REPLAY.md#build-and-stage) and the
commands below with the verified serial and MPI build records. The
staging path is `P=benchmarks/cosmology/ultraviolet/paired/continuous`.
Run the two build jobs first, then submit every printed control directory
independently on REANA. Serial controls request one CPU and MPI controls
two CPUs. Each requests 4 GiB.

```sh
python -B "$P/prepare.py" "$ROOT" root
python -B "$P/prepare.py" "$ROOT" mpi
```

Retrieve the [usual receipts](../REPLAY.md#check-and-archive). Also download
`box/history.tsv` into `trace/box/history.tsv` in each positive case
directory. Stage the comparison with
`python -B "$P/prepare.py" "$ROOT" verify "$ROOT/verify"`.
Submit this directory using one CPU and 2 GiB. To replay from these
records, stage [compare.py](compare.py), [controls.json](evidence/controls.json)
and all seven TSVs from `evidence/` in one worker directory and execute
`python3 -Bu compare.py CONTROLS SOURCE` with the SHA-256 digests of
the JSON and Python files respectively. Check the scientific verdict
inside the report independently of successful workflow completion.
