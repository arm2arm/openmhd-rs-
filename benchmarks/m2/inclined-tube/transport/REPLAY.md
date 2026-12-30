# Replaying the inclined tube transport comparison

All paths below start at the repository root. Read the [protocol](PROTOCOL.md)
for the independently registered cases. The coupled simulations, the
digitized curves and the direct transport controls have separate provenance.

## Check the records

The [run archive](runs.json) stores the seven controls and the simulation
records. It includes the REANA workflow names, exact commands, resource
requests, hashes, start and end times, terminal output and frame digests.
Each receipt binds the input hashes to status zero and the output digest.
The [comparison](compare.py) reconstructs the receipt bytes, checks the
case matrix and runs the cross-case comparisons. It pins the old reports
and [published readings](../figure-15/README.md) separately. These checks
can be replayed with the Python standard library alone.

```sh
set -eu
d=benchmarks/m2/inclined-tube/transport
mkdir -p results
work=$(mktemp -d "$PWD/results/passive.XXXXXX")
python3 -B "$d/compare.py" > "$work/comparison.json"
cmp "$work/comparison.json" "$d/comparison.json"
```

## Recover the fields

With a REANA client configured for the original workflows, continue in
the same shell. The compressed states stay outside Git. Each raw stream
contains a header followed by the little-endian uint64 step number and
nine little-endian binary64 values per cell for each checkpoint. The
values are the three components each of A and B, then the least-squares,
arithmetic-face and limited-face divergence. The x index varies fastest.

```sh
python3 - "$d/runs.json" <<'PY' > "$work/workflows"
import json, sys
for key, run in json.load(open(sys.argv[1]))["cases"].items():
    print(key, run["name"])
PY
while read -r key name; do
    mkdir "$work/$name"
    reana-client download -w "$name" -o "$work/$name" states.bin.xz
    ln -s "$work/$name/states.bin.xz" "$work/$key.xz"
done < "$work/workflows"
python3 -B "$d/compare.py" --raw "$work" > "$work/raw.json"
cmp "$work/raw.json" "$d/comparison.json"
```

For each run, the optional raw replay hashes the compressed file and
checks the step numbers and all frame hashes. It independently recomputes
the seed, orientation, mean field, three divergences and translation
statistics. The replay tolerates 10⁻¹² relative or 10⁻¹⁵ absolute
differences in derived numbers across Python math libraries. The finite
state, mean-field, seed and cross-case checks still apply. The output
table uses the original REANA numbers after this comparison.

The exploratory [spatial analysis](spatial.py) requires NumPy. The plots
also use Matplotlib and the original N = 32 fixed-grid stream supplied by
the [raw release](../../../RAW_OUTPUTS.md). The plotter checks both the
archived SHA-256 and the magnetic statistics before drawing the maps.

```sh
python3 -B "$d/spatial.py" "$work" > "$work/spatial.json"
coupled=benchmarks/m2/inclined-tube/rectangular/full/rows
python3 -B benchmarks/raw_outputs.py fetch "$coupled"
python3 -B "$d/plot_sections.py" "$work/fixed-32.xz" "$coupled/fixed-32.txt.gz" "$work/short.png" --short
python3 -B "$d/plot_sections.py" "$work/full-32.xz" "$coupled/fixed-32.txt.gz" "$work/full.png"
```

## Rebuild or rerun

The [driver](../../../../crates/mhd-vector-pot/examples/inclined-transport.rs)
was cross-compiled for x86-64 Linux musl on Apple Silicon. Use the source
and toolchain in the run archive. The driver and solver sources are
identical for the controls and measurements. Build commands from the
repository root, with the target installed and dependencies cached, are

```sh
export CARGO_TARGET_X86_64_UNKNOWN_LINUX_MUSL_LINKER=rust-lld
export CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16
export CARGO_PROFILE_RELEASE_DEBUG=0 CARGO_BUILD_JOBS=6
set -- --offline --locked --release --target x86_64-unknown-linux-musl \
    -p mhd-vector-pot --features moving-mesh/large-geometry-budget \
    --example inclined-transport
cargo fmt --all -- --check
cargo clippy "$@" -- -D warnings
cargo build "$@"
cargo test "$@" --no-run --message-format=json
```

For new executions follow the [project REANA policy](../../../../docs/REANA.md)
and [phase order](PROTOCOL.md#order-and-checks). Use one serial workflow
per command with the image pinned in `scripts/reana_cases.py` and the
resource requests in the archive. For the Rust controls stage the test
executable as `solver`. The Python controls use `measure.py` and
`test_measure.py`. For numerical cases stage the release example as
`solver` with `measure.py` and the archived `../rectangular/through-32.json`
as `through-32.json`. Set `RAYON_NUM_THREADS` to the recorded thread count.
Use one thread for each of OpenMP, MKL, OpenBLAS and the Rust test harness.
The driver also sets the Rayon pool explicitly. Capture the recorded
command's stdout and stderr together as `progress` and retain the input
hashes, status, output hash and numerical `states.bin.xz`. The runner's
`nproc` output is recorded for provenance. CPU requests and configured
workers alone do not measure achieved parallelism.
