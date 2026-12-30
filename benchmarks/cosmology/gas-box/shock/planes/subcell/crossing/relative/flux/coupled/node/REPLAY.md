# Replay one inserted material node

The [protocol](PROTOCOL.md) was fixed at `af36ea836`. Every build,
test, measurement and reduction runs on REANA. Staging uses original
archives and uncompressed tar packets. No local test executable is
built. The Rust kernel is appended to the collision example only in
the temporary Linux build, alongside the previous one-segment kernel.
Use the pinned image and selected toolchain in the job receipts.

## Build and controls

From the repository root, prepare the independent release build and
profile limiter control. Each command creates REANA staging inputs.

```sh
u=benchmarks/cosmology/gas-box/shock/planes/subcell/crossing/relative/flux/coupled/node
out=results/node-replay
python3 -B "$u/prepare.py" "$out/build"
python3 -B "$u/jobs.py" controls "$out/controls"
```

Submit from the build directory and from each child folder of the
controls directory with `reana-client run -w UNIQUE-NAME -o CACHE=off`.
The build uses four CPUs and 16 GiB. Every other job receives one
CPU, one thread and 2 GiB. Submit independent jobs concurrently.

Download the successful build's `build.json`, `build.log`, `unit.gz`
and `formatted.rs` to `$out/program`. Verify hashes against the
[build receipt](rows/build.json). The original build used revision
`025fc6184`. Its Rust source was formatted on REANA and the exact
formatted input was committed as [node.rs](node.rs), SHA-256
`456b5b5c7fabd317f9a0b0ab452e88caa9a58eaba32c39c47da789136cd9e4e4`.
Use the original revision for the raw input archive. The build checks
workspace formatting, runs targeted Clippy for the collision example
and produces a release test executable with `--no-run`.

```sh
python3 -B "$u/jobs.py" methods "$out/methods" --binary "$out/program"
```

Run each child directory of the methods stage independently and
concurrently. Require one passing test with the expected name in each
workflow, including the original controls, and a passing limiter
result. Check each receipt for successful status, executable digest
and hashes of all commands and output.

## Independent histories

Recover each original `observed.txt.gz` from the [six dense
archives](../../../../rows/cases.json) under a separate tag directory
in `$out/original`. The [previous replay](../../REPLAY.md) gives
an example download. The worker verifies compressed and raw files,
previous native balances, predictor and one-segment checks and
the original score inventory. Every independent step reads an
archived old state. No command starts from a modified endpoint.

```sh
python3 -B "$u/jobs.py" cases "$out/cases" --binary "$out/program" --archives "$out/original"
mkdir -p "$out/rows"
# Run six workers in parallel and save each summary.json as $out/rows/TAG.json.
cp "$u/rows/"{build,controls,methods,cases}.json "$out/rows/"
python3 -B "$u/jobs.py" decision "$out/decision" --records "$out/rows"
```

Repeat the receipt checks before the decision. Retain the fresh
receipts separately. The decision worker compares reproduced
summaries to the original hashes. Omitting `--records` repeats
only the decision from the committed summaries. Its output is
[verdict.json](rows/verdict.json). Full traces remain on REANA as
`trace.json.gz`. Their hashes are in the history receipts. Workflow
success and physical qualification are independent.

## Records

| Stage | Source revision | Count | Evidence |
| --- | --- | ---: | --- |
| Release build | `025fc6184` | 1 | [Status](rows/compile.json), [program and commands](rows/build.json) |
| Limiter | `ad41c35bd` | 1 | [Limiter](rows/controls.json) |
| Internal node and previous controls | `ad41c35bd` | 8 | [Rust tests](rows/methods.json) |
| Matched history | `a7c88bf4a` | 6 | [Cases](rows/cases.json) |
| Joint decision | `25062f7a0` | 1 | [Decision](rows/decision.json) |

The upload of `program.part000` for `om26-nod-a7c88bf4-collision-64-32.1`
ended after 1,703,936 of 2,000,000 bytes. After inspecting the remote
inventory, the launcher uploaded that part again and started the same
workflow. The worker verified the complete compressed and raw program
hashes. No case had to run twice.
