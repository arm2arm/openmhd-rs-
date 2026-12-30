# Replaying the periodic MPI comparison

## Check the archived measurements

The [archive](records.tar.xz) holds the original physical rows of all ten
completed integrations, the results of all fifteen workflows, the two
manifests, the comparison, the profile table and their Python readers.
The ten arrays were taken independently from their case directories
before compression. REANA workflow `om26-m561-2f8183d491-audit.1` checked
each file after extraction, and reran the comparison and profile audit.
On a fresh REANA worker, start in this directory.

```sh
set -eu
echo '1ae70f55d2e5a0b29beb9501a1bf2353ed1c008238cbe28d29ead57454bbc692  records.tar.xz' | sha256sum -c -
mkdir verify
tar -xJf records.tar.xz -C verify
for file in cases.json comparison.json profiles.json run.py compare.py audit.py
do
    cmp "$file" "verify/$file"
done
cd verify
python3 -B audit.py
```

The expected profile SHA-256 is
`43621b0075476cd73b047c53bf9060a7a59046621ae5bb1b679ef122ea21841e`.
The original reduction was `om26-m561-dfc9293752-compare.1` with
[output](comparison.json) SHA-256
`699e7b24a89162c27cbdc6b2aba59536003645c2903b439751727334d153e7cd`.
It required the exact case list and checked the recorded inputs, results,
binary and physical state hashes. The profile audit additionally checks
the process counts, step counts, layouts and case definitions. Raw
checkpoints remain in the individual workflows. The archive contains the
native state, comoving B, nine scalar accounts, potential and heat in that
order, all as little-endian binary64. The history omits elapsed time and
maps the two verified undefined zero-field ratios to zero.

## New executions

Use Linux workers, Rust 1.101.0, MPICH 5.0.3 and one Rayon thread per
process. Compile the MPI workspace at `5d3781dcca415a78708268aef731071ef7a913dd`
using its lockfile. The original build was `om26-uv-d46cb32fb5-mpi.1.3`.
The runner and comparison were added at `09680718a`.

```sh
cd apps/openmhd-mpi
cargo fmt --all -- --check
cargo clippy --locked --offline --workspace --all-targets --all-features
cargo test --workspace --locked --offline --no-run
cargo build --release --locked --offline --example cosmic-box-mpi
```

Stage the executable as `fixture`, with MPICH in the worker environment.
Use a separate empty directory in each REANA workflow with 4 CPUs and
6 GiB. Bring `run.py` and the matching `CASE.json` extracted above.
Drive all the names in [cases.json](cases.json) concurrently once
preflight passes. Example for three ranks with the seed field:

```sh
export RAYON_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export UCX_TLS=self,sysv,tcp
unset OPENMHD_FG20_FILE
python3 -B - <<'PY'
from pathlib import Path
import json, os
from run import run, digest
name = "seed-3"
plan = json.loads(Path(name+".json").read_bytes())["plan"]
measured = run(plan, os.environ.copy())
if "physical" in measured:
    expected = json.loads(Path(name+".json").read_bytes())["physical"]
    print("Physical record identical", measured["physical"] == expected)
print("Executable SHA-256", digest(Path("fixture").read_bytes()))
print(json.dumps(measured, allow_nan=False))
PY
```

The runner writes `physical.bin` and `log` and tests the individual
case. Preserve new timings, build identity and digests under a new
manifest. A new measurement needs its own [comparison](compare.py)
against the newly run references. A different toolchain can change
rounding. The registered comparison limit stays at 1e-11.

For the root workspace build the integration tests with
`cargo test --locked --offline --release -p galaxy-sim --lib --test cosmic_magnetic_divided --test cosmic_magnetic --test cosmic_blocks --no-run`.
Submit each named check from the receipts separately with
`RUST_TEST_THREADS=1 RAYON_NUM_THREADS=1 ./fixture --exact NAME --nocapture`.
Each workflow must find and pass exactly one test.
