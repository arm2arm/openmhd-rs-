# Replay the native IDs, mass selections and MPI handoff

The [native registration](PROTOCOL.md) is at `b549c487b`, the
[source import registration](TRANSFER.md) at `f17a29af7` and the
[next reference epochs](TARGET.md) at `3739109df`. The
[single later pair](NEXT.md) is registered at `9b0c931f9`. All physics and
data analysis run on REANA. Use a configured client with the image in
`reana/remote.py` from the repository root. The [staging helper](stage.py)
only writes raw 1,600,000-byte chunks, checks file and command hashes
against the receipts and writes one workflow per case. It does not
compile or decompress anything.

## Reproduce the membership results from this checkout

All dark component maps needed for the mass selections are committed.
They include singletons and refer to original dark ID order. Their
[encoding and controls](../REPLAY.md) are shared with the earlier
analysis. No external binaries or particle snapshots are needed for
these phases.

```sh
d=benchmarks/cosmology/formation-history/host/matched/ancestry/native
mkdir -p results
work=$(mktemp -d "$PWD/results/native-replay.XXXXXX")
prefix=om-dark-native-$(date -u +%s)
stage_native_phase() {
    phase=$1
    shift
    python3.11 -B "$d/stage.py" "$phase" "$work/$phase" "$@" || return 1
    for folder in "$work/$phase"/*
    do
        (
            cd "$folder" || exit 1
            name="$prefix-${folder##*/}"
            printf '%s\n' "$name" > intent
            reana-client run -w "$name" -o CACHE=off
        ) &
    done
    wait
}
stage_native_phase checks
```

Look up each workflow name and its actual run number. Verify the
`finished` state, the exit code in `receipt` and SHA-256 of `progress`
against the same receipt. Check that the input hashes match the
recorded ones. For the two new controls require `Ran 1 test` and
`OK`. Their durations can vary. The earlier parent and component
[controls](../evidence/controls.json) must also pass.

After these prerequisites, stage both sets of independent reductions
concurrently. The first uses the stored C2 and reference outputs at
000 and 001 and computes both cost estimates. The second uses reference
005 and 006 with the prior 011 maps. The 007 comparison uses the
archived timing estimates and both historical step records. Check
each resulting `progress` against the corresponding JSON in
[evidence](evidence/).

```sh
stage_native_phase resolution &
stage_native_phase targets &
wait
```

The exit of a submission shell is insufficient to confirm a remote
result. If interrupted, inspect the existing intent and workflow ID.
Recover missing uploads or downloads under that same ID. To prepare
a single case, pass `--only KEY` to `stage.py` in a fresh destination.
The `KEY-receipt.json` files include exact workflow names, command
arguments, requested and visible resources, UTC times, command digest,
and the full worker receipts.

## Reproduce the original inputs and live results

Set `archive` to an absolute directory. Use the flat names below.
Read N as 32 or 64. Use unmodified inputs and preserve the original
compression. The worker verifies both compressed and decompressed
solver digests. Source and binary provenance are in
[build.json](evidence/build.json), [build-receipt.json](evidence/build-receipt.json)
and [mpi-build.json](evidence/mpi-build.json). Replaying a previous
measurement does not require the solver to be present in this branch.

| Staged name | Original name or source |
| --- | --- |
| `a-0.0156.bin.gz`, `a-0.0156.bin.ids.gz` | `debeb45f0:benchmarks/cosmology/gas-box/arepo/history/ids/evidence/` |
| `solver.gz` | `om26-uv-9cfae10acd-root.1.2`, `ids-f1e4281f2d/solver.gz` |
| `mpi-solver.gz` | `om26-uv-d46cb32fb5-mpi.1`, `solver.gz` |
| `startN.bin` | `opus-box-24caf2695/collapsing-N/a-0.0156.bin` |
| `old-0-32.bin`, `old-1-32.bin` | `opus-box-24caf2695/collapsing-32/a-0.0476.bin` and `a-0.0909.bin` |
| `ref-K-N.hdf5` for K = 0, 1 | `arepo-check/arepo-N/output/snap_00K.hdf5` |
| `view-K-N.hdf5` for K = 5, 6, 7 | `arepo-check/arepo-N/output/snap_00K.hdf5` |

The fine historical full-file digests used by [pair.py](pair.py)
are from `debeb45f0:benchmarks/cosmology/gas-box/arepo/history/provenance.json`.
Both codes use the unrefined [reference ICs](../evidence/initial.json).
No AREPO code or private radiation tables are needed. Reuse the
original GPU-free single-node REANA image and its pinned Python
dependencies. Each native workflow restores the true step-zero pair
before evolving it. Never synthesize a permutation at a later step.

1. Run `stage_native_phase opening --archive "$archive"`. Verify
   the 4,096-ID comparison and four refusal checks in
   [the origin receipt](evidence/origin-receipt.json).
2. After both control sets pass, submit
   `stage_native_phase boxes --archive "$archive"` and
   `stage_native_phase views --archive "$archive"` concurrently.
   For a replay of the archived reductions, use the actual worker files
   and hashes recorded with this analysis. The trajectory timings in
   new reports will differ. A changed input is a new measurement.
3. For each native job keep `box/a-0.0476.bin`, `box/a-0.0909.bin`
   and `box/restart.bin`, their `.ids` companions, `restore.json`,
   `driver.json` and `box/history.tsv`. Require `restart_equal` and
   two frames at the specified clocks. Compare `groups-K.gz` with
   `native-K-N.gz` in evidence. For each reference job use
   `ref-K-N.gz` instead. For each view compare `payload.gz` with
   `view-K-N.gz`. The stage files for `resolution` and `targets`
   already contain the exact earlier receipts and maps.
4. Save the original job outputs `phase-K.gz` as
   `native-K-N.phase.gz` and `ref-K-N.phase.gz` in `archive`.
   They are little-endian binary64 arrays of N³ rows ordered by
   increasing initial ID, with three comoving coordinates then three
   canonical velocities. Save `box/a-0.0909.bin` as `z10-N.bin`
   and its companion as `z10-N.bin.ids`. Submit
   `stage_native_phase same --archive "$archive"` and
   `stage_native_phase source --archive "$archive"` concurrently as
   the relevant inputs become available. Verify the position and
   membership comparisons and both MPI reports. Rank PIDs and timing
   records can vary. Each MPI workflow retains `box/c2-origin.txt`
   and a checksummed `box/a-0.09090909090909091.bin`.

## Continuing beyond this experiment

Use the original `8f1bc4620` executable with the checked opening,
matching restart pair and `gas-collapsing` motion marker. The
[companion format](opening.py) requires `--dark-ids` at each
restart. A future REANA protocol should bind new output times,
resource budgets and the matched parent hash in advance. Use
`measure.py native` and `measure.py native-pair` on those files as
described in the [native reader instructions](../REPLAY.md#native-use).
The z = 10 import checks only the initial four-rank C3 checkpoint.
A source history must independently preserve the permutation through
each subsequent sort and restart before using those rows as identities.

## Transport integrity

During the MPI staging step the first download of
`box/a-0.0909.bin` from `om26-c3n30d28c391bnative64-native-64.1`
returned success with only 11,910,369 bytes. The SHA-256 comparison
against [the native receipt and frame](evidence/native-64.json)
rejected it. A download of that file alone from the same workflow
returned 48,234,544 bytes with the correct digest. The separately
checked 1,048,688-byte companion was unchanged. The
[64³ MPI inputs](evidence/source-64-receipt.json) correspond to the
verified files. No native trajectory was rerun.
