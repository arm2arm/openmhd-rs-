# Reproduce ST1 and ST2

## Read the archived record

Run these commands from this directory. The programs read saved proposals.
They never invoke the Rust worker, MPI, gravity solver or a new evolution.

```sh
python3 -B audit.py
python3 -B check.py rows > /tmp/st1-summary.json
python3 -B sensitivity.py > /tmp/st1-sensitivity.json
cmp summary.json /tmp/st1-summary.json
cmp sensitivity.json /tmp/st1-sensitivity.json
```

The stored reduction used CPython 3.9.6. Later versions of math.hypot can
round differently in the final places. The digest checks use canonical
JSON, including all individual float values, IDs, accepted step indices
and birth times. The archive strips only extra trailing LF bytes from
progress logs. The recorded count restores the exact original for SHA-256.

## Build from the repository root

Use Rust 1.101.0, installed target x86_64-unknown-linux-musl, rust-lld
and an offline Cargo cache for the locked dependencies. The release
build is local. No executable or test is run in this step.

```sh
set -eu
d=$(mktemp -d)
git archive --format=tar.gz f438d9db25 Cargo.toml Cargo.lock rust-toolchain.toml apps crates > "$d/src.tgz"
cd "$d"
shasum -a 256 src.tgz
tar xf src.tgz
export CARGO_BUILD_JOBS=6 CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16
export CARGO_TARGET_X86_64_UNKNOWN_LINUX_MUSL_LINKER=rust-lld CARGO_BUILD_TARGET=x86_64-unknown-linux-musl
cargo fmt --all -- --check
cargo clippy --locked --offline --all-features -p galaxy-ism --example source-transfer -- -D warnings
cargo build --release --locked --offline -p galaxy-ism --example source-transfer --message-format json >prod.json
cargo test --no-run --release --locked --offline -p galaxy-ism --example source-transfer --message-format json >tests.json
python3 -c 'import json,shutil
for manifest,name in [("prod.json","source-transfer"),("tests.json","source-transfer-tests")]:
    path, = [e["executable"] for e in map(json.loads,open(manifest)) if e.get("executable")]
    shutil.copyfile(path,name)'
shasum -a 256 source-transfer source-transfer-tests
```

| File | SHA-256 |
|---|---|
| src.tgz | `7a510a39156c028273baf9b9beb6371bce0f60526a1527c57a757f85a50cd809` |
| source-transfer | `f709236c009310c6a282a8550bc0ba3c3bf99a54a90e6fbd3fc3cf5ecf6f484a` |
| source-transfer-tests | `6bc83a030194887b485081bf30d743df21c18aa6851c57c3ce5f81e472829328` |

## Run new tests and sources only on REANA

The [Python preflight](preflight/provenance.json), [Rust tests and ST1](rows/provenance.json),
[ST2](mpi/provenance.json) and [CPU repeats](affinity/provenance.json)
give one entry per job with literal argument array, input digests, workflow
ID including attempt, image digest, CPU, memory, dates, exit status, and
output and shell hashes. The Rust revision in rows applies to the binaries.
Use `0105de14ba` for transfer.py, check.py and test_transfer.py,
`d222c57d67` for ranks.py and `f97bbfd7bc` for visibility.py.
Use the repository's `reana/m3/mpi_runtime.py` for MPICH 4.3.2 and
the BSD-3-Clause PyPI wheel
`mpi4py-4.1.1-cp310-abi3-manylinux1_x86_64.manylinux_2_5_x86_64.whl`
renamed to mpi4py.whl. It must hash to
`0a8332884626994d9ef48da233dc7a0355f4868dd7ff59f078d5813a2935b930`.
No wheel is redistributed. The MPI runtime checks the MPICH pin on install.

For each entry stage exactly the named inputs in a fresh directory.
Use source-transfer-tests as executable solver for isop1, source-transfer
for every other job listing solver. Check SHA-256 after unpacking.
Run the recorded args in the image pinned in `scripts/reana_cases.py`
matching image_sha256. Use a single Kubernetes step per workflow with
CPU request and limit set to cpu, memory limit 2Gi, cache off and a
fresh campaign prefix. Set RAYON_NUM_THREADS, OMP_NUM_THREADS,
RUST_TEST_THREADS, OPENBLAS_NUM_THREADS, MKL_NUM_THREADS and
PYTHONDONTWRITEBYTECODE to 1. Capture stdout and stderr together as
progress. Save input and progress SHA-256, return code, nproc and
cgroup CPU and memory values separately. Verify downloaded hashes and
expected test counts before opening each dependent phase.

1. Run each exact Rust method in isop1 and Python method in isopy1
   separately. Each must report exactly one passing test.
2. Run isoar1 and isoar4 concurrently for each registered case, e.g.
   `python3 -B transfer.py early 4`. Check the ST1 reduction and limits
   before MPI source execution.
3. Run `python3 -B ranks.py preflight` on four CPUs. Require the four-
   and two-rank transport checks. Submit the four isompi1 cases together,
   e.g. `python3 -B ranks.py early`. Each uses four ranks then two
   sequentially. Compare digests with every ST1 endpoint.
4. Repeat MPI preflight through visibility.py, then the four-CPU ST1
   and ST2 jobs concurrently, e.g. `python3 -B visibility.py python3 -B ranks.py early`.
   The outer JSON records the original command's complete output hash.
   CPU visibility may vary by node. Require at least four CPUs and
   the same inner hash. No timing or scaling claim follows.
