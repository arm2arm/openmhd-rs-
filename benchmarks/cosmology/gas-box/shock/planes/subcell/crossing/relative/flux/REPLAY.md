# Reproduce the two-volume boundary experiment

The [protocol](PROTOCOL.md) was fixed at `e4ff6f0ad`. All work runs
in the digest-pinned image from `reana/remote.py`. Each REANA workflow
requests one CPU, one thread and 2 GiB. Staging uses uncompressed tar
packets. The workers verify archives, measure errors and compress their
own traces. The native solver and its original files remain unchanged.

| Stage | Source revision | Workflows | Receipts |
| --- | --- | ---: | --- |
| Manufactured controls | `1422e2990` | 5 | [Controls](rows/controls.json) |
| Measured exterior tractions | `aacb54b6f` | 6 | [Cases](rows/cases.json) |
| Joint verdict | `fcc639732` | 1 | [Decision](rows/decision.json) |

## Inputs

Fetch the files named `observed.txt.gz` from the six [original dense
histories](../../rows/cases.json). Use a separate input directory
under the matching tag for each file. A single example follows.

```sh
u=benchmarks/cosmology/gas-box/shock/planes/subcell/crossing/relative/flux
out=results/flux-replay
mkdir -p "$out/original/collision-64-16"
reana-client download -w om26-win-9a0443a2-collision-64-16.1 \
    -o "$out/original/collision-64-16" observed.txt.gz
```

Recover the remaining tags in parallel. Each tag has the form
`collision-N-rate`. If an archive has expired, see the [original
recorder](../../REPLAY.md). The [reader](../history.py) checks the
summaries, compressed and raw history digests, every frame and every
transition. The [observer](evaluate.py) also checks the previous
native scores and the two independent tractions on both patch edges.

## Staging and verification

Run the three stages below in order. Each command creates a set of
directories. From each child directory submit a separate workflow with
`reana-client run -w UNIQUE-NAME -o CACHE=off`. Submit the members of
a stage concurrently. Do all numerical execution on REANA. Require
finished status, exit code zero in `receipt` and matching hashes for
the script, tar, progress file and any summary before proceeding.

```sh
python3 -B "$u/jobs.py" controls "$out/controls"
# Run all five controls on REANA and require five PASS records.
python3 -B "$u/jobs.py" cases "$out/cases" --archives "$out/original"
mkdir -p "$out/rows"
# Run all six histories on REANA. Store each summary.json as $out/rows/TAG.json.
cp "$u/rows/controls.json" "$u/rows/cases.json" "$out/rows/"
python3 -B "$u/jobs.py" decision "$out/decision" --records "$out/rows"
# Run the last workflow on REANA and inspect the advance field.
```

The decision checks the fresh summary hashes against the original
receipts. Keep the fresh receipts separately. To repeat only the final
reduction, omit `--records` and use the committed summaries. Detailed
per-step traces remain on REANA as `trace.json.gz`. The case receipts
give their hashes. A completed workflow can return a negative
[scientific decision](rows/verdict.json).

The initial submission of `om26-cfx-fcc63973-verdict.1` reported a
parameter error after upload. The workflow was still in the created
state. After checking both uploaded file sizes, starting the same
workflow with `reana-client start -w om26-cfx-fcc63973-verdict.1 -o CACHE=off`
succeeded. No workflow or measurement was duplicated.
