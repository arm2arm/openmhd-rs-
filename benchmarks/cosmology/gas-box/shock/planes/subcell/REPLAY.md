# Replay on REANA

This study reads existing binary64 gas states. It has no new solver
build, expanding evolution, magnetic field or production option.
The [protocol](PROTOCOL.md) was committed at `51432a567`. All 17
workflows used a single CPU and thread, 2 GiB and the digest from
`reana/remote.py`. Each REANA step verifies all inputs with SHA-256
before reading them. The receipts give the command hashes, dates,
resource observations, stdout hashes and full workflow IDs.

| Wave | Source | Jobs | Receipts |
| --- | --- | ---: | --- |
| Exact and manufactured controls | `b2fe8651c` | 4 | [controls](rows/controls.json) |
| Projected states and gas collisions | `5247e4291` | 12 | [cases](rows/cases.json) |
| Decision and sample phase | `b45b650e5` | 1 | [decision](rows/decision.json) |

The upload of `om26-pcs-5247e429-gas-4096-1p35.1` succeeded but its
first start request returned a parameter error. Its status was still
`created`. Starting that same workflow again queued it successfully.
Only that one run contributed to the measurement.

## Inputs

* [The six states](../sampling/states) at 2048 and 4096 layers were
  restored unchanged from `23cf29e01`, with the original
  [capture](../sampling/capture.py), [digests](../sampling/provenance.json)
  and [averaging routines](../sampling/restrict.py). The manifest also
  lists a 32-layer run unused here. The replay verifies the selected
  rounded profiles against the original `reference-N.json` files.
* The isolated histories were measured in the
  [velocity-based pressure study](../../../../coupled-box/material/collision/strain/velocity/RESULTS.md).
  Restore the six `collision-N-rate.txt.gz` files from
  [raw-cosmology-strain-velocity.tar](../../../../../RAW_OUTPUTS.md)
  to the corresponding `strain/velocity/rows` folder, or pass their
  folder with `--archives`. Use a REANA staging workflow for extraction
  when needed. This measurement reused existing raw files. The original
  packet and balance readers verify compressed and decompressed hashes,
  metadata, every reported step and all 33 recorded pairs.

## Procedure

From the repository root, stage each wave only once its predecessors
finish. The staging command copies inputs and writes the pinned serial
specifications. Run each child in its own folder with
`reana-client run -w UNIQUE-NAME -o CACHE=off`, submitting every child of
the same wave concurrently. Do all computation on REANA. For each
workflow download `receipt` and `progress` and check for successful
termination and matching SHA-256 values before proceeding.

```sh
u=benchmarks/cosmology/gas-box/shock/planes/subcell
out=results/subcell-replay
python3 -B "$u/jobs.py" controls "$out/controls"
# Run all four children. Require four PASS records.
python3 -B "$u/jobs.py" cases "$out/cases"
mkdir -p "$out/rows"
# Run all twelve children. Collect their files here as described below.
cp "$u/rows/controls.json" "$u/rows/cases.json" "$out/rows/"
python3 -B "$u/jobs.py" decision "$out/decision" --records "$out/rows"
```

Before staging the decision, place each downloaded `summary.json` in
`$out/rows/TAG.json` and, for the collisions, `frames.json.gz` in
`$out/rows/TAG.frames.json.gz`. Here TAG is the child folder name. The
large per-layer frame packets remain in the six REANA workspaces.
Retrieve them from the recorded workflows or regenerate them during
the cases wave. The decision checks these hashes against the archived
receipts. Keep the fresh receipts separately for comparison. A successful
decision workflow can return `advance = false` in `summary.json`.

Each isolated output retains work both on and away from the true
crossing. The final phase breakdown was added after the per-case
measurements to locate off-target changes. It adds no acceptance test.
