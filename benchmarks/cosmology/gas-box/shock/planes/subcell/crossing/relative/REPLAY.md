# Replay using the original dense frame archives

The [protocol](PROTOCOL.md) was committed at `5de965c48`. There are
eleven new serial REANA workflows. The same pinned worker image from
`reana/remote.py` is used throughout. Each workflow requests one CPU and
2 GiB and uses one thread. All tests, decompression, measurements,
compression and reductions run on REANA. This is a read-only analysis,
so it does not rebuild or evolve the solver.

| Stage | Source revision | Count | Workflow IDs and checksums |
| --- | --- | ---: | --- |
| Manufactured controls | `01fee9b08` | 4 | [Controls](rows/controls.json) |
| Dense history replay | `7bdfffd4c` | 6 | [Cases](rows/cases.json) |
| Independent limits by side and interval | `c833a4851` | 1 | [Decision](rows/decision.json) |

## Inputs

Fetch `observed.txt.gz` for each case tag from the REANA workflow
listed in the [original dense receipts](../rows/cases.json). The tag
has form `collision-N-rate`. Put each file under its own tag directory
below a fresh input folder. For example, from the repository root

```sh
u=benchmarks/cosmology/gas-box/shock/planes/subcell/crossing/relative
out=results/relative-replay
mkdir -p "$out/original/collision-64-16"
reana-client download -w om26-win-9a0443a2-collision-64-16.1 \
    -o "$out/original/collision-64-16" observed.txt.gz
```

Recover the other five in parallel from the corresponding workflow
names. If an archive has expired, use the [original recorder](../REPLAY.md)
to recover that trajectory. The dense replay worker checks the original
summary hash, gzip hash, decompressed frame hash and step inventory,
repeats all frame and pair balance checks and reproduces the previous
native scores before accepting an observation.

## Reproduce the comparison

Each command below writes staging folders. Submit every child of a
stage concurrently with `reana-client run -w UNIQUE-NAME -o CACHE=off`
from its own folder. Each packet is an uncompressed tar containing
the specified scripts, original compressed history when applicable
and metadata. Do not execute the generated shell command locally.
Check each worker's `receipt` and `progress` and require exit status
zero and matching SHA-256 values before the next stage.

```sh
python3 -B "$u/jobs.py" controls "$out/controls"
# Run the four controls. Require four PASS records.
python3 -B "$u/jobs.py" cases "$out/cases" --archives "$out/original"
# Run all six cases. Store each summary.json as $out/rows/TAG.json.
mkdir -p "$out/rows"
cp "$u/rows/controls.json" "$u/rows/cases.json" "$out/rows/"
python3 -B "$u/jobs.py" decision "$out/decision" --records "$out/rows"
```

The last stage checks the reproduced hashes against these original
receipts. Keep the fresh receipts separately. For a table replay alone
omit `--records` to use the committed summaries. The decision output
`summary.json` is [verdict.json](rows/verdict.json). The status of
the workflow is separate from the scientific field `advance`.
Each replay's detailed step records are retained on REANA as
`trace.json.gz`. Their hashes appear in the case receipts.

Two initial starts returned a parameter error after the upload, for
`om26-rj-7bdfffd4-collision-256-16.1` and
`om26-rj-c833a485-verdict.1`. Both were still in the created state.
After checking the inventory, starting each existing workflow with
`reana-client start -w NAME.1 -o CACHE=off` succeeded. Neither needed a
second workflow or a repeated measurement.
