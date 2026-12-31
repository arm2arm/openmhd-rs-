# Reproducing the moving-volume power experiment

Run the following from the repository root with Rust 1.101.0, the
x86_64-unknown-linux-musl target, rust-lld and the locked crates cached.
The source archive excludes benchmark evidence. These commands only
build binaries. The exact commands for execution are stored in the
receipts alongside each input and output digest.

```sh
set -eu
rev=1d9d0e861bc71f44490979b9f420fa9bb2820538
out=$(mktemp -d)
git archive --format=tar.gz "$rev" Cargo.toml Cargo.lock rust-toolchain.toml apps crates > "$out/src.tgz"
cd "$out"
shasum -a 256 src.tgz
tar xf src.tgz
export CARGO_BUILD_JOBS=6 CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16
export CARGO_TARGET_X86_64_UNKNOWN_LINUX_MUSL_LINKER=rust-lld CARGO_BUILD_TARGET=x86_64-unknown-linux-musl
cargo fmt --all -- --check
cargo clippy --locked --offline --all-features -p cosmology --example volume-expansion -- -D warnings
cargo build --release --locked --offline -p cosmology --example volume-expansion --message-format json >prod.json
cargo test --no-run --release --locked --offline -p cosmology --example volume-expansion --message-format json >tests.json
```

Select the sole non-null executable in each JSON stream. Absolute source
paths can affect executable and checkpoint hashes. Stage each selected
binary on REANA as `solver`, verify the transferred SHA-256, chmod +x,
disable workflow caching and use the container image pinned in
`scripts/reana_cases.py`. For reader tests stage just `test_power.py`
and `power.py`. Set RAYON_NUM_THREADS, RUST_TEST_THREADS, OMP_NUM_THREADS,
OPENBLAS_NUM_THREADS and MKL_NUM_THREADS to one. Follow the [registration](PROTOCOL.md)
for release order and resource limits. Run the exact `args` arrays
from [Rust receipts](rows/provenance.json) and [reader receipts](controls/provenance.json)
one per workflow, concurrent within each release. Preserve combined stdout
and stderr as bytes, exit status, resource receipt and SHA-256. Do not
reuse a case name for a new submission.

From this directory, replay only the archived data with Python 3.9+.

```sh
python3 -B archive.py | diff -u archive.txt -
python3 -B power.py rows first | diff -u first.json -
python3 -B power.py rows all | diff -u results.json -
```

The [earlier reduced packet](../through-d.json) and [manifest](../rows/provenance.json)
are sufficient for the field-difference calculation in `archive.py`.
The original uncompressed per-cell histories of that earlier experiment
are absent from this checkout. `archive.py` compares the recorded digest
identifiers and recomputes the signed balance from stored force and kick
rows. The fresh campaign instead verifies the actual downloaded bytes.

For the [strip check](MATERIAL.md), stage `material.py`, `power.py` and
`test_material.py` according to [its own receipts](material-controls/provenance.json).
Replay with `python3 -B material.py rows | diff -u material.json -`.
All reader controls ran with 1 GiB. Authenticate every saved receipt and
the input scripts before reducing. This verification reads files only.

```sh
python3 -B -c '
import hashlib, json
from pathlib import Path
for folder in map(Path, ("rows", "controls", "material-controls", "sampling-rows", "sampling-controls")):
    meta = json.loads((folder/"provenance.json").read_bytes())
    for name, run in meta["runs"].items():
        body = (folder/(name+".txt")).read_bytes()
        assert hashlib.sha256(body).hexdigest() == run["archived_sha256"]
        raw = body + b"\n"*run["trailing_lfs_removed"]
        assert hashlib.sha256(raw).hexdigest() == run["output_sha256"]
        assert run["return_code"] == 0
        for key, sha in run["inputs"].items():
            if key == "solver":
                binary = "volume-expansion" + ("-tests" if "--exact" in run["args"] else "")
                assert meta["binaries"][binary] == sha
            else:
                assert hashlib.sha256(Path(key).read_bytes()).hexdigest() == sha
    print(folder, len(meta["runs"]))'
```

The embedded solution metadata and output digests identify this build.
The source tarball digest depends on the git archive and compression
implementation. Build-only job 613869 was still in the scheduler queue
when the local cross-build became available. It later completed.
The case binaries came exclusively from the cross-build.

## Live particle sampling

Repeat the archive and build from revision
`a673ce157971644a3a3f46694a5fcb1f06210adb` in a fresh directory.
Use the [separate Rust receipts](sampling-rows/provenance.json) and
[reader receipts](sampling-controls/provenance.json) in the order
specified by the [sampling registration](SAMPLING.md). The reader
controls stage `power.py`, `sampling.py` and `test_sampling.py`.
After verifying these records, run from this directory

```sh
python3 -B sampling.py sampling-rows repeat | diff -u repeat.json -
python3 -B sampling.py sampling-rows all | diff -u sampling.json -
python3 -B budgets.py
```
