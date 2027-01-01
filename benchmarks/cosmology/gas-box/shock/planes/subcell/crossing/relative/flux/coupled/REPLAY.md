# Reproduce the one-step coupling

Use the [frozen protocol](PROTOCOL.md) at `2aae947b5`. The subsequent
build commit fixes the relative link to the original native limits.
All computation, compilation, tests, compression and measurement
ran on REANA. Staging uses uncompressed tar packets and the original
archives. Each stage checks its inputs before the next stage.
No installed solver or workspace source file changes.

## Build and independent controls

Use the repository's [Linux build stager](../../../../../../../../../../scripts/prepare_linux_build.py)
with the [test-only addition](coupled.rs). Run the following from the
repository root. Each staging command creates input files for REANA.
Use fresh local directories and unique workflow names.

```sh
u=benchmarks/cosmology/gas-box/shock/planes/subcell/crossing/relative/flux/coupled
out=results/coupled-replay
python3 -B "$u/prepare.py" "$out/build"
python3 -B "$u/jobs.py" controls "$out/controls"
```

Submit from the build directory and from each child of the controls
directory with `reana-client run -w UNIQUE-NAME -o CACHE=off`. The
limiter is independent of the build. The build uses four CPUs and
16 GiB. Every other workflow uses one CPU, one thread and 2 GiB.
The digest-pinned image and Rust toolchain checksums are recorded
in the receipts. No test runs in the build job.

Download `build.json`, `build.log`, `formatted.rs` and `unit.gz` into
`$out/program`. Require a successful build, passing checks, and
matching program and formatted-source digests. The measured build
used source commit `ffa526ce9` and appended the output of rustfmt to
the temporary collision module. The committed kernel is that exact
formatted input, SHA-256 `b77364d1f684c9807d334887fa8d110a885ab3e312c48984fc66f0987a5b08a4`.
To reproduce the raw input archive use the build revision. The list
of commands in [build.json](rows/build.json) identifies the release
configuration, the workspace formatting check and targeted Clippy
check. The test executable is built with `--no-run` and enumerated.

```sh
python3 -B "$u/jobs.py" methods "$out/methods" --binary "$out/program"
```

Submit one workflow per child, in parallel. Require each receipt
to show the verified executable hash and the progress file to show
one passed test with the expected name. Also require the independent
limiter to print its PASS line. Save the original receipts and each
new run separately.

## Histories and decision

Recover the six original `observed.txt.gz` files in parallel using the
[archive instructions](../REPLAY.md). Preserve their separate tag
directories under `$out/original`. The history worker verifies both
raw and compressed digests. It also checks the previous predictor
results against the [six archived inputs](../rows/cases.json).
Use the same release executable for all cases.

```sh
python3 -B "$u/jobs.py" cases "$out/cases" --binary "$out/program" --archives "$out/original"
mkdir -p "$out/rows"
# Submit all six history workers and retain each summary.json as $out/rows/TAG.json.
cp "$u/rows/"{build,controls,methods,cases}.json "$out/rows/"
python3 -B "$u/jobs.py" decision "$out/decision" --records "$out/rows"
```

Submit each case directory independently and concurrently. Require
finished status, exit code zero and matching hashes for all scripts,
packets, executable and results. The decision stage checks the fresh
summary hashes against the original reference receipts. To repeat
only the decision use the committed summaries by omitting `--records`.
The worker output `summary.json` is [verdict.json](rows/verdict.json).
The detailed per-step traces remain on REANA as `trace.json.gz`.
A successful job can record a negative scientific decision.

## Registered runs

| Stage | Source revision | Workflows | Records |
| --- | --- | ---: | --- |
| Release build | `ffa526ce9` | 1 | [Status](rows/compile.json), [commands and program hashes](rows/build.json) |
| Limiter | `3d56b178f` | 1 | [Python control](rows/controls.json) |
| Coupling and original solver controls | `3d56b178f` | 5 | [Rust tests](rows/methods.json) |
| One-step histories | `ebfb153a3` | 6 | [Cases](rows/cases.json) |
| Joint verdict | `9dca0116b` | 1 | [Decision](rows/decision.json) |
