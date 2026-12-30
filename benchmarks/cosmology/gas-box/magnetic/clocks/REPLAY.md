# Replaying the magnetic clock checks

Use a clean checkout of `acc862ae9f8e9dd3dbb0ad331ec7825741f3d18d` for the
build inputs. For each directory below, submit the generated `reana.yaml`
to REANA under the name in `intent` with caching off. Keep the final JSON
array from `status -w NAME.1 --json` in `status.last`, the worker log in
`logs.last` and the files declared in the workflow outputs in `out/`.
Keep the name, run number, start, end and status fields of the finished
workflow (`name`, `run_number`, `started`, `ended`, `status`) as a JSON
object in `done`. All Rust commands and solver runs execute on Linux workers.

## Builds

Use the repository root as the working directory. The following commands
stage source files and checksum-verified crate archives without building
anything locally.

```sh
u=benchmarks/cosmology/ultraviolet
work=results/field-clocks
python3 -B "$u/prepare.py" "$work" --magnetic
```

Submit `root` and `mpi` in parallel. The two independent
[workspace checks](../../../ultraviolet/REPLAY.md#workspace-preflight)
go under `$work/preflight/root` and `$work/preflight/mpi`. Use the same
worker, profile and output names as that recipe, and the digest from the
new plan for each manifest. Each build reserves four CPUs and 16 GiB.
The workspace runs compile test targets. They do not execute the full suite.

## One case per workflow

Use the control files at `c74936623d7c5fd40adf96703f756d7f43d566d0` with
the same work directory. Each line printed below names a directory to
submit as an independent workflow. Stage the serial group after the root
build and the two-rank group after the MPI build. Launch independent cases
concurrently. Each requests 4 GiB. The Rust test programs normally use one
CPU. The two owner-layout tests reserve three CPUs. The MPI cases use two
ranks with one CPU each.

```sh
m=benchmarks/cosmology/gas-box/magnetic/clocks
for group in blocks magnetic units coupled
do
    python3 -B "$u/stage.py" "$work" "$group"
done
python3 -B "$m/stage_checks.py" "$work" root
python3 -B "$m/stage_checks.py" "$work" mpi
```

The [protocol](PROTOCOL.md) gives the assertions, units and scope. Check
the archived workflow files and executable hashes using the verifier in
this directory once the four builds and all 29 controls have finished.

```sh
python3 -B "$m/archive.py" "$work" "$work/verified"
```

No external initial conditions or private UV tables are required. The
uniform catalogue and short source fixtures are generated on the workers.
