# Replaying the dark membership test

The [registration](PROTOCOL.md) is at `38344f8cc`. The two readers, the
six controls and the join are at `12bdd4a56`. The [summary](summary.py)
and [raw staging helper](stage.py) are at `9f56986a0`. Use a configured
REANA client from the repository root. Each case requests one CPU and
one thread with a 900 s command limit in the original pinned image.
Workers reported Python 3.11.6, NumPy 1.26.4, SciPy 1.11.3 and h5py
3.10.0. No external program or solver is built. No private inputs.

## Reproduce the membership table without the particle files

The archived [inputs to the join](evidence/extracts.json) are sufficient
for an independent replay of the actual memberships. The five small
gzip files contain every parent or component index, including singletons.
Each name also has a JSON file with checksums of the compressed bytes
and the recovered little-endian uint32 array. The decoder in
[lineage.py](lineage.py) undoes a lossless XOR with the integer row
number divided by the recorded stride. This is storage compression only.
No row-based assumption is made by the particle matcher.

* `initial.gz` gives the original coarse row of each original fine row.
* `004-32.gz`, `004-64.gz`, `011-32.gz` and `011-64.gz` give each initial
  row's group label at that output. Each label is the smallest initial
  row among that group's members. Add N+1 for the corresponding dark ID,
  where N is the number of dark particles on the grid.
* The joined JSON exposes IDs. Its 2 × 2 selection matrix is indexed by
  whether the coarse parent group (row) and fine group (column) pass their
  cuts. Zero means below the cut. One means selected. Every entry counts
  fine particles. The full matrix sums to 262,144.

The commands below only stage raw files and submit independent jobs.
Use a fresh prefix, first for the join, then for the plot after checking
the [join receipt](evidence/joined-receipt.json). The figure uses the
exact [archived join](evidence/joined.json).

```sh
d=benchmarks/cosmology/formation-history/host/matched/ancestry
mkdir -p results
work=$(mktemp -d "$PWD/results/ancestry-replay.XXXXXX")
prefix=om-dark-parent-$(date -u +%s)
stage_ancestry_phase() {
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
stage_ancestry_phase join
```

Check the actual workflow ID and status, retrieve `progress` and
`receipt` and verify the exit status and output digest for each case.
On any interrupted submission check the original ID before recovering
the missing pieces. Verify both calculated and recorded input hashes.
Run `stage_ancestry_phase plot` after the join and compare the
[summary receipt](evidence/summary-receipt.json) and `membership.png`.
A changed plotting environment can alter the PNG hash.

## Reconstruct all inputs from snapshots

Set `archive` to an absolute directory. Stage each original file there
once. The exact [control inputs](evidence/controls.json) include
three files at `debeb45f0` under
`benchmarks/cosmology/gas-box/arepo/history/ids/evidence`. Keep the
original names `a-0.0156.bin.gz`, `a-0.0157.bin.gz` and
`a-0.0157.bin.ids.gz`. These compressed native files are copied verbatim.
The workers decompress them. A checkout without that historical commit
can retrieve the same inputs from the recorded control workflow.

For each N in 32 and 64 use the following flat names. The REANA
[extraction receipts](evidence/extracts.json) retain the hashes and
original workflow names. All unrefined reference snapshots come from
the [matching separate-program run](../../../../gas-box/arepo/PROTOCOL.md).
No AREPO code is included. The original OpenMHD runs used the C2
Collapsing motion with no stellar sources or magnetic field.

| Name to stage | Original file |
| --- | --- |
| `startN.bin` | `opus-box-24caf2695/collapsing-N/a-0.0156.bin` |
| `icsN.hdf5` | AREPO conversion `ics-N.hdf5` for `arepo-N` |
| `004-N.hdf5` | `arepo-N/output/snap_004.hdf5` |
| `011-N.hdf5` | `arepo-N/output/snap_011.hdf5` |

For the full sequence run `stage_ancestry_phase checks --archive "$archive"`
before any particle analysis. Require all six controls to pass separately.
Run `stage_ancestry_phase input --archive "$archive"` next. Verify that
the five `progress` records and each worker's `payload.gz` equal their
corresponding JSON and gzip files in Git, then run the join and the plot
as above. Recreating the commands does not require the raw files when
replaying the join alone.

## Native use

The opt-in unrefined driver at `8f1bc4620` writes `DXID0001` with
`--dark-ids`. The 16³ control uses a real reordered state and its
companion. For *new* matching 32³ and 64³ outputs with these exact
opening files, run the following command separately on REANA at each
resolution, with the same Python sources and dependencies as the
reference jobs.

```sh
python3 -B measure.py native "$side" a-0.0156.bin snapshot.bin snapshot.bin.ids
```

Save stdout and `payload.gz` as `native-32.json`, `native-32.gz`,
`native-64.json` and `native-64.gz`. Supply them with the retained
`initial.json` and `initial.gz` to a separate `python3 -B measure.py native-pair`
workflow. Require the registered epoch, source hashes and motion for
any proposed comparison. Native inputs that differ in their opening
bytes require a new map and registration. The historical 32³ and 64³
post-sort states have no ID companions, so that pair cannot be replayed.
A C3 source continuation would also need verified continuity from a
tracked C2 parent. No source continuity is inferred by this reader.
