# Replay the MPI atomic-gas controls

Use a fresh REANA workspace for every independent case. Only small
records and uncompressed staging inputs are prepared locally. All
compilation, MPI launches, checkpoint packing, inspection of native
records and numerical comparisons take place on REANA workers.
Keep the [registered bounds](PROTOCOL.md) fixed when repeating.

## Check the archived measurements

Stage [compare.py](compare.py) and the [earlier serial and local-peer
receipts](../runs.json) as `serial.json`. Use the one-CPU, 2 GiB
reduction image identified in the case receipts. For the control gate
supply [controls.json](controls.json) as `runs.json` and run

```sh
python3 -B compare.py controls
```

With the final [runs.json](runs.json), run the full comparison

```sh
python3 -B compare.py full
```

The [control](controls-proof.json) and [full](full-proof.json)
receipts give the exact commands and stdout digests. The reader
checks the executable and MPICH archive, workflow names, intervals
and ordering, source identities, input checkpoint hashes, recovered
native and diagnostic fingerprints, exact budgets, mass and energy
limits, and the earlier 8³ trajectories.

## Fresh build

In a clean checkout of `05105456f4f9c60b78b13a613f04450a1a329e5f`,
stage the uncompressed Git source and already locked registry files.
Use new empty paths for the base and overlay. In the
example below `$BASE` and `$DELTA` are absolute paths and `$NAME` is
a fresh REANA workflow name.

```sh
python3 -B scripts/prepare_linux_build.py "$BASE" --mpi --example cosmic-carbon-mpi
```

The base predates the new MPI example. This command only stages files.
In the checkout containing these receipts run

```sh
d=benchmarks/cosmology/cooling-tables/cii/expanding/mpi
python3 -B "$d/stage.py" "$BASE" "$DELTA"
cd "$BASE"
reana-client run -w "$NAME" -f materialize.yaml -o CACHE=off
```

[prepare.py](prepare.py) verifies the exact base manifest
`a71f282ea06f0a2dfa2e42c2b9db8020841053e241f7a69a97e3078f0c850ed5`
and reassembles the two archives. After checking completion and
[preparation.json](preparation.json), use the same workspace to compile the exact
[example](../../../../../../apps/openmhd-mpi/examples/cosmic-carbon-mpi.rs).
No test or evolution takes place during compilation.

```sh
cd "$DELTA"
reana-client upload -w "$NAME.1" mpicarbon-rel1.py mpicarbon-rel1-source.json
reana-client restart -w "$NAME.1" -f mpicarbon-rel1-spec.yaml -o CACHE=off
```

Use the run number returned by REANA. The archived release used
`.1.2` after a separate formatting pass. The [build worker](build.py)
checks the base file bytes before applying only the three recorded
changes under `apps/openmhd-mpi`. Rust 1.101.0, libclang 18.1.1 and
MPICH 5.0.3 use pinned hashes. The toolchain, vendored sources and
targets live under /tmp. The four-CPU, 16 GiB build runs locked
formatting, strict Clippy and release compilation with LTO off,
16 codegen units and stripped symbols. Verify all recorded statuses,
MPI linkage, executable and packed checksums before releasing cases.

## Fresh cases

Use the per-case shell commands from [runs.json](runs.json) as
`execute.sh`. Stage [worker.py](worker.py),
[mpi_runtime.py](../../../../../../reana/m3/mpi_runtime.py) and the
verified compressed release executable as `unit.xz`. The worker fetches
only the pinned MPICH runtime, verifies the digest and unpacks it
under /tmp. Each reader also needs its writer's returned `outgoing.xz`
as `input.xz` and its original stdout bytes as `parent.json`. Update
checksums and run numbers on a new build while preserving all limits.
The driver never accepts a different parent checksum.

Request and limit one CPU per MPI rank and 4 GiB per workflow. Run
`bash execute.sh` with cache disabled. Use one process group per case
and submit each group of ready independent jobs concurrently.

| Group | Two ranks | Four ranks | Reader inputs |
| --- | --- | --- | --- |
| 1 | marker | start-table, start-policy, start-owner | None |
| 2 | | read-table, read-policy, read-direct, read-damage | marker |
| 3 | | pristine-direct, pristine-line | None |
| 4 | cool-half, heat-half | cool-direct, cool-line, heat-direct, heat-line | None |
| 5 | | read-live, cool-resume, heat-resume | cool-half, cool-half, heat-half respectively |

Verify completion, the script and output digests and the per-job
checks before proceeding. After group 3 require the independent
control reduction to pass before group 4. After group 5 run the full
comparison. Preserve any failed workflow and its output. New names,
timestamps and executable hashes can differ, so use the fresh
identifiers for replay while preserving the original receipts.
