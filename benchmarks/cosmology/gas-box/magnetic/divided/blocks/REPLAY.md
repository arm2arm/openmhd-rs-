# Reproducing the MPI clock experiment on REANA

## Replay the physical comparisons

The archive contains independent rows from the twelve completed
integrations, all seventeen case records, the plans, the original
comparison and the code that checks it. Work in a fresh directory
on a Linux worker with one CPU, 3 GiB and Python 3.10 or later.
From this directory, check [the receipts](receipts.json) and replay
without submitting new simulations.

```sh
set -eu
python3 -B - <<'PY'
from hashlib import sha256
import json
from pathlib import Path
index = json.loads(Path("receipts.json").read_bytes())
def check(name, digest):
    if sha256(Path(name).read_bytes()).hexdigest() != digest:
        raise ValueError(name)
check("controls.json", index["control_receipts"])
check("cases.json", index["cases"])
for run in index["reductions"]:
    for name, digest in run["outputs"].items():
        check(name, digest)
PY
mkdir verify
tar -xJf records.tar.xz -C verify
for f in cases.json comparison.json profiles.json run.py compare.py audit.py
do
    cmp "$f" "verify/$f"
done
cmp ../run.py verify/baseline.py
cmp ../compare.py verify/common.py
cd verify
python3 -B audit.py
```

[The audit](audit.py) reruns the [reduction](compare.py), reads the
original ranks, legs, bin populations, solver identity and file digests,
and recomputes [the profile table](profiles.json). The physical record
is little-endian binary64 with the native header, gas and dark state,
comoving B, nine scalar magnetic accounts, potential and heat. A case
contains its entire history except elapsed seconds. Only the two
ratios first verified to be undefined for zero field are stored as zero
in the normalized comparison. The original restart directories are outside this compact replay.
The solver reconstructs ghosts when loading a checkpoint.
Native state, companion and exported field digests check continuation.

The [fresh replay receipt](replay.json) for
`om26-mclock-6569412bea-replay.1` covers all 39 extracted members and
17 trials. The first attempt failed during workflow parameter expansion
before the worker started. The same commands in a script passed with
the same input files. The archive SHA-256 is
`05df26c4099d8905ada1e95ed411ddb572df76579b5dd6394fcd20156bc654eb`.
The expected profile SHA-256 is
`ed1538633052294996ced8e111aeab520f7b1a4750e03e97636e9b89bdc264c6`.

## Fresh integrations

Use solver source `68a316cbf68b613ecceb0d7d261c3d0300686476` and
the two Cargo lockfiles. Build the examples in separate fresh REANA
workflows with 4 CPUs and 16 GiB. See [the build and individual test
receipts](controls.json) for the actual commands and Rust version. The
workspace test commands compile the targets. Run the named Rust tests
in independent workflows before the [MPI cases](cases.json).

```sh
# Workspace
cargo fmt --all -- --check
cargo clippy --locked --offline --workspace --all-targets --all-features
cargo test --workspace --locked --offline --no-run
cargo build --release --locked --offline -p galaxy-sim --example cosmic-box

# MPICH workspace
cd apps/openmhd-mpi
cargo fmt --all -- --check
cargo clippy --locked --offline --workspace --all-targets --all-features
cargo test --workspace --locked --offline --no-run
cargo build --release --locked --offline --example cosmic-box-mpi
ldd target/release/examples/cosmic-box-mpi
```

For each trial, stage the MPI binary as `fixture` in a fresh Linux
workflow with 4 CPUs and 6 GiB. Supply MPICH 5.0.3, the runtime used to
link it. Copy `run.py`, `baseline.py` and the case JSON from the replay
directory. This example reruns the seeded three-rank case. Replace
`seed-3` with each case in the manifest, including both references and
the negative tests.

```sh
export RAYON_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export UCX_TLS=self,sysv,tcp
unset OPENMHD_FG20_FILE
python3 -B - <<'PY'
from pathlib import Path
import json, os
from run import run, digest
case = json.loads(Path("seed-3.json").read_bytes())
print("New executable SHA-256", digest(Path("fixture").read_bytes()))
result = run(case["plan"], os.environ.copy())
for key in ("clock", "physical", "native", "field", "comoving", "rejected"):
    if key in case:
        print(key, result[key] == case[key])
print(json.dumps(result, allow_nan=False))
PY
```

Keep fresh plans and hashes separate from the archived run. Each
successful case writes `physical.bin` and a log. The original controller
`execute.py` also checked the supplied parts of the binary and the
Python inputs, recorded the case and log digests, and used
`mpi_runtime.py` to install the pinned runtime. Run the comparison
and profile audit in dependent workflows on the new records. Use the
original limits in [PROTOCOL.md](PROTOCOL.md).
