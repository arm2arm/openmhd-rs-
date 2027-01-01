# Replaying the moving threshold comparison

Use REANA for builds, tests, evolutions and reduction. The controls
use public inputs only. No private radiation capability is required.

## Executables

Build the serial `cosmic-box` example in the root workspace and
`cosmic-box-mpi` in `apps/openmhd-mpi` following the
[UV build procedure](../../../REPLAY.md#build-and-stage). The MPI
solver used revision `b87464ba3`. The serial test correction in
`e9b3c54dc` changes only a test. Revision `db77a9987` adds a
post-advance rollback check and a stale-threshold restart check.
The executable code of both drivers is identical across those revisions.
Use the command lines, CPU and memory settings and hashes in
[receipts.json](evidence/receipts.json). Test the root UV and cooling
integration targets and the serial example. Require clean formatting
and Clippy on both workspaces, successful MPI tests and complete
dynamic linkage before starting the controls.

## Each trajectory

Use the [original C2 parents](../../../../cooling-tables/coupled/parents/PROVENANCE.md)
and [paired epochs](../../../paired/evidence/both/cases.json). The
`reference` field identifies the archived case with matching resolution,
clock, field and draw seed. The `donor` identifies the retained REANA
workspace supplying only the parent bytes. Its earlier evolution and
seed are irrelevant. Require the exact SHA-256 of `parent.bin` from
the selected report before proceeding. Never overwrite an earlier run.

For each report `evidence/control-*.json` then `evidence/box-*.json`,
create an empty working directory. Place the original `parent.bin`
there. Serialize the report's `parent` object to `parent.json` using
Python `json.dumps(parent, sort_keys=True, indent=2)+"\\n"`. Copy
the following files by basename.

- [measure.py](measure.py), [PROTOCOL.md](PROTOCOL.md),
  [response.py](../response.py), [compare.py](../../compare.py),
  [reference.py](../../../reference/reference.py) and
  [volume.py](../../../volume.py)
- [cosmic_formation.py](../../../../../../scripts/cosmic_formation.py)
  and [mpi_runtime.py](../../../../../../reana/m3/mpi_runtime.py)
- The MPI build's `build.json` including `wheels`, command status and
  warning counts, and its `solver.gz`. For a rebuild update the binary
  and build digests throughout the new receipts.

Create `inputs.json` with that same JSON encoding. Map every file above
and `parent.json` to its SHA-256 hex digest. The large `parent.bin` has
its own digest in `parent.json`. Check the input hashes against the archived
report. Use `python3 -Bu measure.py SHA256_OF_INPUTS_JSON` on 8 CPUs
and 24 GiB. The driver installs the pinned MPICH runtime, uses one
thread per process and records the full argument vectors. It checks
the clock, pressure, inventory and output identities. Retrieve
`result.json` and check its hash against the worker's `Verified` line.
The four controls must pass and the uninterrupted and resumed atomic
volume records and pressure histories must match exactly before the
twelve larger histories run in parallel.

## Comparison

For a standalone check, stage [reduce.py](reduce.py),
[receipts.json](evidence/receipts.json), all 16 case reports with their
archived names and the original [paired archive](../../../paired/evidence/both/cases.json)
as `reference.json`. Check the hashes against the
[summary](evidence/summary.json) first. Run `python3 -Bu reduce.py`
on one CPU and 2 GiB and compare `result.json` with the summary.
[The reduction receipt](evidence/reduction.json) records its digest.

## Exploratory phase diagnosis

The [phase check](phase.py) was added after the 27-step synthetic
atomic run had one dense cell but zero gross formation. Apply the same
check to the 54-step counterpart. Reuse the verified final `box`
directory, its original `parent.bin` and that case's JSON report as
`trajectory.json`. This calculation reads the final gas only. It
cannot determine the entry history of a particular cell.

Follow the trajectory manifest convention, using `phase.py` instead
of `measure.py` and excluding `mpi_runtime.py`. Use the original
[one-zone build](../REPLAY.md) and its matching `solver.gz` and
`build.json`. Serialize the phase report's `parent` field as
`parent.json`. On one REANA CPU with 4 GiB run
`python3 -Bu phase.py SHA256_OF_INPUTS_JSON`. The reader verifies
the full endpoint against the trajectory report, selects all cells
above threshold or with any cold mass and includes rows 23997 and
110448 from the [prior investigation](../README.md). It asks the
source code for the initial regime of those cells before the frozen
response calculation. Only that initial regime is used here.
