# Reproduce the two halo comparisons

Use the repository root as the working directory. The lightweight
checks use Python 3.12 and the standard library. The physical inputs
and commands are in the receipts, with one workflow per case. The
large native snapshots stay in the REANA workspaces.

## Audit the saved measurements

```sh
d=benchmarks/cosmology/formation-history/host
python3 -B "$d/verify.py"
```

[The verifier](verify.py) checks job commands, resource requests,
input identities and output digests, the four halo searches, the
[13 initial controls](evidence/controls.json), the
[diagnostic test](dense/evidence/diag-test.json), the
[ten transport controls](dense/evidence/rcontrols.json) and the
stored ledgers. A successful audit checks that a verdict follows
from the records. The failed original restart must remain visible.

## Reduce the native snapshots

The files `runs.json` map the case name to a workflow name, command,
resource requests, input checksums, solver output and completion
receipt. From a REANA account with read access retrieve each named
`state.zip` into `$archive/CASE/`. Use the original workflow and
check both size and SHA-256 if a transfer is interrupted. The initial
z = 1 transfer needed one repeated download from the same workflow.
The solver was run once for that case.

```sh
export archive="$PWD/results/host/archives"
python3 -B - "$d" "$archive" <<'PY'
import json, pathlib, subprocess, sys
d, dest = map(pathlib.Path, sys.argv[1:])
for folder in [d/'evidence', d/'dense/evidence']:
    for case, job in json.loads((folder/'runs.json').read_bytes()).items():
        target = dest/case
        target.mkdir(parents=True, exist_ok=True)
        if not (target/'state.zip').exists():
            subprocess.run(['reana-client', 'download', '-w', job['name'],
                            '-o', str(target), 'state.zip'], check=True)
PY
python3 -B "$d/measure.py" "$archive" > "$archive/late.json"
cmp "$archive/late.json" "$d/evidence/results.json"
python3 -B "$d/measure.py" "$archive" --z4 > "$archive/early.json"
cmp "$archive/early.json" "$d/dense/evidence/results.json"
python3 -B "$d/slices.py" "$archive" "$archive/haloes.png"
python3 -B "$d/slices.py" "$archive" "$archive/hosts.png" --final
python3 -B "$d/history.py" "$archive/history.png"
```

The [reduction](measure.py) checks the ZIP identity, embedded file
digests, checkpoint page digests, physical row layout, units and
motion. It independently constructs the group catalogue, recovers
the thermal and baryon inventories, replays the source histories and
compares positions using the nearest periodic image. The [plot](slices.py)
also needs NumPy, SciPy and Matplotlib. The colour scale shows the
physical density divided by the recorded threshold on both panels.

## Original failed starts

For each `*-rejected.json` in [dense/evidence](dense/evidence), retrieve
the workflow's `progress`, `receipt` and `box/*.tsv` into a separate
directory, preserving that structure. The `name` and `case` fields
supply the last two arguments to [the partial reader](dense/interrupted.py).

```sh
python3 -B "$d/dense/interrupted.py" "$partial" z4shared \
  om26-c3h306e4f9ac0z4shared-test.1 > "$partial/replay.json"
cmp "$partial/replay.json" "$d/dense/evidence/z4shared-rejected.json"
```

The trace replay used the shared arguments and a binary with additional
diagnostics. The failed receipts bind the raw stdout digest. Only
the relevant error lines and public tables are archived in the
repository. There is no final ZIP for these failures.

## Rebuild and run on REANA

| Component | Source revision |
| --- | --- |
| [Original collapsing 64³ parent](../../gas-box/motion/README.md#to-repeat) | `24caf2695` |
| Initial MPI solver, both parents | `c4b5dc17b` |
| [Redshift-one driver](run.py) when first submitted | `6b9937889` |
| [Driver with redshift-four support](run.py) | `6e4f9ac00` |
| Owner diagnostic | `ecbe85e05` |
| Transport retry | `1c318433a` |

For each solver revision use Rust 1.101.0, x86-64 Linux, MPICH 5.0.3,
release, LTO off and 16 codegen units. The [MPI example](../../../../docs/galaxy/COSMIC_MPI.md#start-with-an-evolved-halo)
documents the binary arguments. The runner expects the release
executable as `solver` and the matching MPICH runtime archive as
`mpi.tar`, with `bin/mpiexec` and `lib/` at the archive root.

```sh
CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16 \
  cargo build --locked --release --manifest-path apps/openmhd-mpi/Cargo.toml \
  --example cosmic-box-mpi
```

Use a fresh directory per workflow. Provide the driver, solver,
MPI archive, [parent reader](parent.py), [catalogue](../../../../scripts/cosmic_groups.py)
and the selected C2 snapshot as `parent.bin`. Supply the corresponding
[late](evidence/parent.json) or [early](dense/evidence/z4.json)
selection as `parent.json`. Set `RAYON_NUM_THREADS`, `OMP_NUM_THREADS`,
`OPENBLAS_NUM_THREADS` and `MKL_NUM_THREADS` to 1. Request 24 GiB and
one CPU per rank. Run `timeout 2700 python3 -B run.py CASE` in each
workflow. Follow the [late](PROTOCOL.md) and [early](dense/CONTINUATION.md)
orders. The state-only transfer must pass before releasing the three
clock cases concurrently. The late prefix also starts at that point.
The resume case additionally needs its validated `state.zip` as
`previous.zip`. Preserve the same checks and thresholds on future
runs. Workflows using different binaries need independent receipts.
