# Reproduce the expanding [C II] comparison

All compilation, formatting, Clippy, tests, physics, packing and numerical
comparison run on REANA. Local work is limited to staging uncompressed
files from Git, submitting workflows and reading small returned records.
The volume limits were registered at `2a2db1352`. The [density correction](DENSITY.md)
and additional rollback check were registered at `4f27e0092` after the
[first control failure](first-controls.json), before any volume histories.

## Verify the archived measurements

In one REANA job with one CPU and 2 GiB stage these files by basename.

* [compare.py](compare.py), [reference.py](reference.py),
  [measure.py](../measure.py) and [reduce.py](../../reduce.py)
* [first-controls.json](first-controls.json) and [runs.json](runs.json)

Run the command below and compare the emitted digest and bytes with
[comparison.json](comparison.json) and [results.json](results.json).
Use the container digest in the records and keep numerical threads at one.

```sh
python3 -B compare.py runs.json > results.json
```

The reader verifies the first failed control and absence of volume runs
on that release. It checks hashes for the unchanged four independent
reference jobs, exact test commands, executable identities, time ordering,
transfer signs, conservation, optical depths, resolution and temporal
errors. The recorded cgroup CPU setting on these workers was
`max 100000`. The specs requested and limited one CPU per test and
four CPUs for compilation. The commands set their own thread limits.

## Rebuild on a fresh workflow

First reproduce the [atomic-line Linux build](../REPLAY.md) at
`86c1cfd4927ba6ed38fffc5d011016779d811a07` in a fresh workspace.
That build supplies verified `source.tar`, `registry.tar`, extracted
registry archives and worker scripts. The exact base plan SHA-256 is
`0ea06ee2455bd71c5daedd65e4d65f8aac2868b883de21a35512995d6533a02f`.
Retain this workspace and its outputs. The original source and driver
archives must match that plan before applying the source changes.

In this checkout use [stage.py](stage.py) at the repository root.
It reads the committed files from the exact tested revision,
checks the inventory of changed build inputs and reproduces the source
overlay, [worker](build.py) and specification digests. In the commands
below `BASE` names the fresh, completed atomic-line build including its
run number. Use a fresh base so that no prior overlay files are replaced.

```sh
d=benchmarks/cosmology/cooling-tables/cii/expanding
python3 -B "$d/stage.py" results/cii-box-repeat
cd results/cii-box-repeat
reana-client upload -w "$BASE" carbon-rel2.py carbon-rel2-source.json
reana-client restart -w "$BASE" -f carbon-rel2-spec.yaml -o CACHE=off
```

The worker checks all base input and overlay hashes, extracts to /tmp,
applies only the recorded replacement files and verifies the registry
against Cargo.lock. It checks workspace formatting, lints the two test
targets with warnings denied, compiles both in release mode and compares
the list of discovered tests. The release uses pinned Rust 1.101.0,
16 codegen units, stripped symbols and no LTO. Verify the report before
using either returned XZ archive. Each archive holds one test executable.

## Run independent cases

The [control archive](first-controls.json) includes four reference jobs
with their full commands. Stage the three Python inputs for each of those
jobs, one workflow per command, using both step counts per redshift.

```sh
python3 -B reference.py cool 128
python3 -B reference.py cool 256
python3 -B reference.py heat 128
python3 -B reference.py heat 256
```

For each Rust test use the corresponding program archive as `unit.xz`
and its [recorded command](runs.json) as `execute.sh`. Adjust the packed
and executable checksums if a rebuild changes them. Execute
`bash execute.sh` separately in one CPU, 2 GiB REANA workflows. The
worker unpacks the archive and verifies both hashes before running the
single named test. Submit all six earlier cooling and nine new carbon
controls concurrently. Keep the two-to-three-peer tests in process.
Verify every job receipt, the program, script and progress hashes,
the exact test name and one pass per job before submitting all eight
`box_` histories concurrently. Preserve any failure and stop there.

Save new workflow numbers, start and end times and raw output bytes.
The archived reader pins the original workflow names, cgroup records
and first control failure. Adapt those metadata checks for a clean
repeat, keeping the registered numerical checks and original receipts.
A replay with a different compiler, model digest, closure, CMB profile
or timestep sequence is a separate comparison.
