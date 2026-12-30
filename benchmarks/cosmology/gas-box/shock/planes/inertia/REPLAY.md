# Replay the cold sheet with consistent inertia

The [protocol](PROTOCOL.md) was fixed at `623d4718b`. The control
uses exactly the plane example, curvature archives and measurement
rules restored from `23cf29e0114b5d4131fad54c0e722528fba39932`
in `6d6474f11`. The four [solver fingerprints](baselines.json)
come from that commit's plane and compact provenance files.

## Existing measurements

Use Python 3.11 or newer for lightweight staging. Run all jobs on
REANA. The following stages the archived reduction without any new
evolution. Use a fresh name and disable caching.

```sh
d=benchmarks/cosmology/gas-box/shock/planes/inertia
root=results/plane-inertia
python3 -B "$d/jobs.py" reduce "$root/report"
(cd "$root/report/scores" && reana-client run -w "$WORKFLOW" -o CACHE=off)
```

[reduce.py](reduce.py) decompresses the six histories on the worker
and checks every digest. It first recovers the original curvature
failures. [cold.py](../cold.py) measures both sides and applies the
[profile limits](../../PROTOCOL.md). The kinetic check integrates
the square of the linear velocity using two Gauss points on each
mass interval. No kinetic difference is added to thermal energy.
The calculation uses the [recorded 4096-layer profile](../../rows/reference-4096.json)
and the original independent formula for pure compression.

Compare the returned `scores.json` digest with the `scores.json`
line of the [recorded receipt](rows/reduce.json). The input rows
are the three archived curvature histories under [layers](../layers/)
and the three new ones under [rows](rows/). The JSON reports errors
as fractions except entropy in dex. The front displacement equals
the sum of the signed relative radius error at fixed reference mass,
the change due to selecting a different mass and the difference
between centre and boundary interpolation. The per-side `near`
entries are zero-based layer from the plane, inward canonical velocity,
width and specific thermal energy. Velocity variation is the sum of
absolute changes inside the reference mass divided by peak inflow.

## Fresh jobs

The [release build](rows/build-workflow.json) used source
`d7667c40db897cc8f8975dc460ae5d3e21b275a3`. The remote formatter
joined one wrapped expression in `plane-work.rs`. Both source files
in `03295c40d` match the [compiled hashes](rows/build.json). The
build uses Rust 1.101.0, locked vendored dependencies, 16 codegen
units, LTO off and a temporary build directory on the Linux worker.

Each command below only stages uncompressed source or small verified
inputs. Submit the workflows separately with caching disabled. Submit
all ready cases concurrently. Use four CPUs and 16 GiB for the build,
one CPU and 2 GiB for each control, profile or analysis job with BLAS,
OpenMP, Rayon and the test harness limited to one thread.

```sh
python3 -B "$d/jobs.py" build "$root/build"
python3 -B "$d/jobs.py" readers "$root/readers"
# After a successful build, store build.json, unit.gz and solver.gz in $root/bin
python3 -B "$d/jobs.py" methods "$root/methods" --binaries "$root/bin"
# Only after all fourteen controls succeed
python3 -B "$d/jobs.py" profiles "$root/profiles" --binaries "$root/bin"
```

Check `build.json` against the digest in the job log. Check both
compressed executables against the build record. Check child
`execute.sh` and `progress` checksums against their receipts,
require status zero, and require exactly one passing Rust method
where applicable. Compare the four archived command digests with
[baselines.json](baselines.json). The two [reader cases](rows/readers.json)
must each print PASS. The [method records](rows/methods.json) retain
all commands, outputs for unit tests, workflow names and resources.
The full workspace test suite is outside this experiment.

For a new reduction, save each profile's `profile.gz` under its
case name followed by `.txt.gz`. Record the SHA-256 of each raw
`progress` as `runs[case].output_sha256` in a new `profiles.json`
beside the three files. Verify it and the packed digest against
the job receipt. Pass that folder to `jobs.py reduce` with
`--rows`, keeping the measured archive separate.
