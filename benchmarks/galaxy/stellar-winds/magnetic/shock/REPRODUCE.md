# Replay the carried-field collision study

The [protocol](PROTOCOL.md) was frozen at `f4fd4c55571c21168c478e27132e97cd723edab6`.
The release test executable comes from `9cbae8879b3ae2bab95bf9a03b366dd985b7f7d2`
on top of the heating branch `287b20140a3cff0a05403942f04a1ff05546f92a`.
The [previous finer shocks](../heat/unit.txt) were run at
`75c023ef746e2d06e6506d7b36cf15fb803d3c6d`. The magnetic sources are identical
from there to the heating branch tip. Changes in the cell splitting code do
not enter this fixture. The instrumentation only changes test code.

## Check the downloaded results

Run from the root of this checkout. Only Python 3 and its standard library
are needed for the numbers. No job is submitted.

```sh
d=benchmarks/galaxy/stellar-winds/magnetic/shock
python3 -B "$d/convergence.py" --receipts
python3 -B "$d/convergence.py"
python3 -B "$d/convergence.py" --csv > /tmp/shock-profiles.csv
python3 -B "$d/convergence.py" --check-archive
```

**The final command exits 1 on the archived measurements.** It checks
the prespecified ±0.00005 rule against all 18 values from the original
N ≥ 192 runs. N = 96 retains its original Rust assertions. The default
report prints the same archive verdict and all measured rows, including
discrepancies. The receipt check is independent of these numerical
comparisons. With Matplotlib 3.9.4, `python3 -B "$d/plot.py" /tmp/shock.png`
plots the measured values without substituting archived ones.

Each [row file](rows/) contains the workflow name with run number, the
SHA-256 of its submitted script, the exact Rust test output, then the
remote receipt. The receipt gives the UTC interval, architecture,
`nproc`, CPU and memory cgroup limits, binary checksum, exit status
and output checksum. [convergence.py](convergence.py) reconstructs the script,
checks each identity and checksum and requires exactly one completed
test in each log. It checks the reference values, fit failures, time
sequence, conservation, positivity and the consistency of the means
in the nested windows. Use `--partial` only during collection.

The CSV has one row per case, snapshot and window, in the dimensionless
units of the [protocol](PROTOCOL.md). All errors are fractions. `rho`,
`p` and `Bz` are signed relative errors of volume means. The `mae`
columns are volume means of absolute relative errors. The last column
is ⟨Bz⟩/(0.8 ⟨ρ⟩) − 1. `mass` and `energy` are signed fractional
changes. `momentum` is the magnitude of the change in units of initial
mass times inflow speed. The minima and both dimensionless divergence
measures cover the entire box. `steps` counts outer intervals.
`gas_steps = 4` sets the target number of gas steps per outer interval.
[The gas clock](../../../../../crates/galaxy-sim/src/system.rs)
chooses the substeps adaptively within that interval.
`linear` counts cumulative substitutions of linear fits in the evolution.
`missed` counts failed magnetic reconstructions at the measurement.

## Rebuild and prepare independent workflows

The original host was Apple Silicon, using Rust 1.101.0
(`4fe83d837d4fb63f0c49e9bf5c74ea07cb8ced25`, LLVM 23.1.8) with the
`x86_64-unknown-linux-musl` target. The original Cargo.lock SHA-256
is `b2a6b6733605fb8fa117a41949cd397f9d27bdb8976ec2dc502b88f927d663fe`.
Use the frozen source for the Rust build and keep the reporting scripts
from this checkout. The build below compiles the library tests without
executing them. It assumes the target and dependencies are installed.

```sh
export CARGO_TARGET_X86_64_UNKNOWN_LINUX_MUSL_LINKER="$(rustc --print sysroot)/lib/rustlib/aarch64-apple-darwin/bin/rust-lld"
export CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16 CARGO_BUILD_JOBS=6
mkdir -p results
cargo test -p galaxy-sim --lib --release --no-run --target x86_64-unknown-linux-musl \
    --offline --locked --message-format json > results/shock-build.jsonl
python3 -B - <<'PY'
import json, shutil
with open('results/shock-build.jsonl') as f:
    binary, = [line['executable'] for line in map(json.loads, f) if line.get('executable')]
shutil.copyfile(binary, 'results/shock-solver')
PY
d=benchmarks/galaxy/stellar-winds/magnetic/shock
python3 -B "$d/prepare.py" controls results/shock-solver results/shock-controls
python3 -B "$d/prepare.py" profiles results/shock-solver results/shock-profiles
```

The measured binary SHA-256 is
`b5e143cdb550ee4b118e7ff3d1cd56168605ecccad620d44a86b758ea10b040b`.
A rebuild at another path or with another toolchain may differ. Use one
binary for all cases and retain its actual hash. The preparer only stages
inputs. It uses the project image pinned by digest in
[scripts/reana_cases.py](../../../../../scripts/reana_cases.py).
The staged scripts, workflow specifications and binary parts reproduced
the 54 submitted files byte for byte with the measured executable.

Submit each control directory to REANA in parallel, one workflow per
directory, with a new unique name and caching disabled. For instance,
inside one directory use `reana-client run -w "$unique_name" -o CACHE=off`.
Verify all four control workflows finished with matching binary and
output checksums and exactly one passing test each. Only then submit all
14 profile directories concurrently in the same manner. Download
`progress` and `receipt` for each workflow and keep new evidence separate
from the archived rows.

Each workflow declares four CPUs and 4 GiB. Rayon has four workers,
with the Rust harness, OpenMP, MKL and OpenBLAS limited to one each.
With those settings, `nproc` reported 1. The recorded CPU and memory
cgroup limits were `max 100000` and 4294967296 bytes. No CPU reservation
can be inferred from these measurements.
