## Reader and restart contract

Use the matched, unrefined `cosmic-box gas START.csv GROUP END HOURS FOLDER --dark-ids`
in a fresh folder and supply the same option on every restart. The
sidecar for each native `NAME.bin` is `NAME.bin.ids`. Keep the initial
`a-0.0156.bin`, motion marker, the restart pair and both files of
each snapshot. For the grouped dark particles, the native initial
row i after the existing Z-order IC sort has the AREPO label N+1+i
as verified for the [historical initial conditions](../RESULTS.md).
This is a grouped IC convention, not a raw CSV ID. No gas ancestry
is implied.

The companion has ASCII magic `DXID0001`, little-endian u64 N,
32-byte SHA-256 of the entire initial native file, 32-byte SHA-256
of the entire current native file, N little-endian u32 IDs in native
dark row order and SHA-256 of those preceding 80+4N bytes. Native
rows retain their original f64 layout, comoving Mpc/h, 10¹⁰ solar
masses/h and a times peculiar km/s. The restart loader checks both
bindings, sizes, version, checksum and the full permutation. A tracked
restart without the companion fails. A default gas restart refuses
a companion to avoid losing the track. Each file is replaced separately.
After interruption a mismatched pair fails closed. Keep a complete backup
pair. Use one job per folder, with immutable inputs during reads.
Checksums detect file mixups and corruption, not deliberate resigning.

`reader.read_tracked(path)` returns the usual `judge.read` state with
`dark["ids"]` in native order. Use `track.order(dark["ids"], N+1)`
as the index into every dark array to obtain IC order. Match the
origin digest across epochs. There is no fallback for historical
native files without companions.

## Replay

From the repository root, for a read-only replay of downloaded outputs
with NumPy available, use

```sh
ids="$PWD/benchmarks/cosmology/gas-box/arepo/history/ids"
dest=$(mktemp -d)
for file in "$ids"/evidence/*.gz; do
    gzip -dc "$file" > "$dest/$(basename "$file" .gz)"
done
(cd "$dest" && python3 -B "$ids/reader.py" a-0.0156.bin restart.bin a-0.0157.bin)
```

For the displacement cross-check, apply the following to the unpacked
files in that directory with `ids` on PYTHONPATH. This reads the
manufactured states only.

```python
import numpy as np
from reader import read_tracked
from track import away, order

first = read_tracked("a-0.0156.bin")["dark"]
last = read_tracked("a-0.0157.bin")["dark"]
rows = order(last["ids"], 4097)
for position in [last["place"][rows], last["place"]]:
    r2 = (away(position-first["place"])**2).sum(axis=1)
    print(np.sqrt(r2.mean()), np.sqrt(r2.max()), (r2 >= (25/16)**2).sum())
```

Here `restart.bin` is the input at step 63. The output restart
is byte-identical to the output epoch and is stored once.
See [controls.json](controls.json) for source and executable hashes,
workflow IDs, argv, inputs, receipts, output hashes, logs, default
inventory checks and reader measurements.

Build from each recorded commit using `git archive --format=tar.gz REV Cargo.toml Cargo.lock rust-toolchain.toml apps crates`.
Extract each into its own directory. Use Rust 1.101.0, Linux
x86_64-unknown-linux-gnu, Zig 0.14.1 with linker wrapper
`exec zig cc -target x86_64-linux-gnu.2.28 "$@"`, release LTO off,
16 codegen units, locked offline, default features. Run workspace
format checks and targeted strict Clippy before execution. Build with

```sh
export CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16
export CARGO_TARGET_X86_64_UNKNOWN_LINUX_GNU_LINKER=/absolute/path/to/wrapper
target=x86_64-unknown-linux-gnu
cargo build --release --locked --offline --target "$target" -p galaxy-sim --example cosmic-box
# New source only. Compile, do not run.
for name in cosmic_ids cosmic_motion; do
    cargo test --no-run --release --locked --offline --target "$target" -p galaxy-sim --test "$name"
done
```

Use separate concurrent serial REANA workflows with the recorded
image digest, exact command and resource declarations. Stage the
indicated binary as `solver` and check its hash. Set
`RAYON_NUM_THREADS`, `RUST_TEST_THREADS`, `OPENBLAS_NUM_THREADS`,
`MKL_NUM_THREADS` and `OMP_NUM_THREADS` to 1. For the Python methods
stage `reader.py`, `test_reader.py`, `../track.py` and `../../../judge.py`
flat. The preparation method uses `COSMIC_ID_FIXTURE=.` in a fresh
working directory. Verify five printed hashes. One interrupted upload for the first
incompatible-mode check was completed in its original created workflow
before it started. After all corrected
preflight checks pass, give each of the three independent step cases
the two native inputs and `motion.txt` from preparation. Only the
opted-in one gets the two companions. Compare both native output
files across all three jobs, check companion inventory, and run the
reader on archived pairs.
