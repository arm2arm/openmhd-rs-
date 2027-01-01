# Replaying the bounded galaxy comparison

## Check the archived measurements

On a REANA worker, stage this directory in an empty working directory.
Use Python 3 with the standard library, tar with xz support, and 2 GiB
of memory. The [receipts](receipts.json) identify both remote jobs.
The comparison ran first, then a separate audit regenerated it, checked
the data, and unpacked and compared every member of the archive.

```sh
set -eu
echo '88272cb054c559d0eb0f13ef20bf215a883ffa2343af2f656b132249f454e7b9  records.tar.xz' | sha256sum -c -
mkdir verify
tar -xJf records.tar.xz -C verify
for file in cases.json comparison.json profiles.json run.py compare.py audit.py
do
    cmp "$file" "verify/$file"
done
cd verify
python3 -B audit.py
```

The expected result is
`08657d3b0e9e042d3b062c601b05a0f04b4a1b9dfdb48a2145add097ac1dc6d3`.
The [audit](audit.py) checks the source, run plans, one shared executable,
workflow names, state digests, step and rank counts, balanced payloads,
all eight comparisons and nine guards. It reconstructs the owner changes
and recomputes mass, momentum, gas and particle kinetic energy, thermal
energy, unpaid gravity work, magnetic energy and field norms. It takes
the gravitational potential energy from the original output. These
sums check the rows and their interpretation. They cannot establish
the accuracy of the gravity or magnetic solvers.

Each accepted case holds two consecutive little-endian binary64
states in `CASE.bin`. The [writer](../../../apps/openmhd-mpi/examples/galaxy-field-mpi.rs)
starts each with 27 diagnostics, followed by 4,096 gas rows of 22
numbers and 64 particle rows of eight. Each gas row holds ID, position,
mass, total fluid energy, thermal energy, volume, momentum, four tracers,
B, A and heat. Each dark row holds ID, mass, position and velocity.
The normalized divergence entries in a zero-field history are zero
placeholders for two undefined ratios. The original checks run before
substitution. Profiles, plans and workflow names are stored separately.
Phase arrays hold invocation count, elapsed ns, communication calls,
communication ns, sent words, received words and reduced words.

## Repeat the experiment

Use the source at `d6fd1a0e013b15b0e0814f9c3b8a31c29cf90028` with
Rust 1.101.0, MPICH 5.0.3, the committed lockfiles and Linux workers.
The comparison and audit scripts were added at `aa5bed284` and
`f46e113fd`. The [build receipts](controls.json) include the original
commands. In `apps/openmhd-mpi` on the build worker, run

```sh
cargo fmt --all -- --check
cargo clippy --locked --offline --workspace --all-targets --all-features
cargo test --workspace --locked --offline --no-run
cargo build --release --locked --offline --example galaxy-field-mpi
```

Once preflight succeeds, stage the binary as `fixture` beside `run.py`
and a case record from the unpacked archive. Use one fresh REANA
workflow per name in [cases.json](cases.json), submitted concurrently,
with 4 CPUs and 6 GiB per case. Provide MPICH and its libraries. The
example below repeats the two-to-three rank restart.

```sh
export RAYON_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export RUST_TEST_THREADS=1 UCX_TLS=self,sysv,tcp
unset OPENMHD_FG20_FILE
python3 -B - <<'PY'
from pathlib import Path
import json, os
from run import run, digest
record = json.loads(Path("from-2-to-3.json").read_bytes())
result = run(record["plan"], os.environ.copy())
print("Binary SHA-256", digest(Path("fixture").read_bytes()))
if "physical" in result:
    print("Physical record identical", result["physical"] == record["physical"])
print(json.dumps(result, allow_nan=False))
PY
```

Keep each new `log` and `physical.bin` with its input plan, binary
identity and workflow status. New timings and executable hashes require
a fresh manifest. Compare each new state against the corresponding
new reference with [compare.py](compare.py) at the registered 1e-11
limit. The archive is a portable replay of the original measurement.

For the root workspace repeat formatting, lint and test compilation,
then build the release fixtures with
`cargo test --release --locked --offline -p galaxy-sim --test system --test magnetic_start --lib --no-run`.
Submit each of the 16 checks in [controls.json](controls.json)
in its own REANA workflow with one thread and the appropriate executable
using `./fixture --exact NAME --nocapture`. Require one matching test
and one pass per job. The root workspace test programs were compiled
but the full workspace suite was not executed in this experiment.
