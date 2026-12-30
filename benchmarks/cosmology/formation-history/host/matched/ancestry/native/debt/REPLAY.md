# Replay the thermal audit

The [protocol](PROTOCOL.md) was committed at `c20097928` following
the [native trajectory report](../README.md) at `6f10d7055`. Each
case ran separately on REANA with one CPU, one thread, 4 GiB, a 900 s
limit and the repository image. [stage.py](stage.py) stages immutable
raw chunks only. Its command and input digests must match the recorded
ones, including the solver inputs inherited from the earlier work.
From the repository root with a configured REANA client, prepare the
three independent controls.

```sh
d=benchmarks/cosmology/formation-history/host/matched/ancestry/native/debt
mkdir -p results
work=$(mktemp -d "$PWD/results/debt-replay.XXXXXX")
prefix=om-dark-work-$(date -u +%s)
stage_thermal_phase() {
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
stage_thermal_phase checks
```

Look up the actual ID of each submitted job, require `finished` and
download `receipt` and `progress`. Verify exit status zero, all input
digests and the SHA-256 of `progress` in the receipt. Each test must
record one executed case and `OK`. The duration can vary. Recover
interrupted uploads under the original workflow ID.

After the controls pass, `stage_thermal_phase summary` reproduces the
[combined result](evidence/balance.json) directly from the ten
archived reports and their receipts. The summary checks each digest,
recombines the two species' kinetic energies with separate positive
and negative work and closes the gas phase census independently.
No raw particle files are required for these four cases.

## Reconstruct all ten input reports

Use the [original archive](../REPLAY.md) names for `startN.bin` and
`ref-K-N.hdf5`, where N is 32 or 64 and K is 0 or 1. In the same
flat directory put the following outputs from the original
[32³](../evidence/native-32-receipt.json) and
[64³](../evidence/native-64-receipt.json) native REANA workflows.

| Staged name | Archived output |
| --- | --- |
| `z20-N.bin` | `box/a-0.0476.bin` |
| `z20-N.bin.ids` | `box/a-0.0476.bin.ids` |
| `z10-N.bin` | `box/a-0.0909.bin` |
| `z10-N.bin.ids` | `box/a-0.0909.bin.ids` |

Check every frame and sidecar hash before use. A client success code
during download of the 64³ z = 20 file accompanied only 28,972,302
bytes. The same workflow returned the required 48,234,544 bytes on
the next retrieval. Only that verified file entered the audit.
The earlier z = 10 transport recovery is recorded in the
[native replay](../REPLAY.md#transport-integrity).

Set `archive` to the absolute directory and run
`stage_thermal_phase inputs --archive "$archive"` after controls.
This submits two independent opening analyses and the four AREPO
readers. As each opening passes, stage both native epochs of its
resolution with `stage.py native "$work/KEY" --only KEY --archive "$archive"`
and submit each resulting folder in the same way, substituting
`box-K-N` for KEY. With both openings verified the shorter command
`stage_thermal_phase native --archive "$archive"` stages all four.
Use one of these forms only. Verify each returned JSON against its
archived counterpart. The ten archived measurements in Git are the
exact inputs for the summary above. New workflow IDs, dates and
timings change receipts even if measured quantities are identical.

## Reading the reports

The [measurements](evidence/) record volume, mass, heat, cell and
work shares for each subset. Each share uses the whole box's own
total for that field. Null means zero denominator. The ratio
`negative_per_mass_over_mean` divides the negative work share by
the mass share. The `phase` list index is three times the zero-based
density bin plus the temperature bin. The `octant` index is the sum
of 4, 2 and 1 for x, y and z coordinates in the upper half of the box.
The phase map uses the same fixed neutral mass per particle in both
codes. The test of later group sampling uses only the exact 007
dark member list from the [prior join](../evidence/target-7.json).

The first submission of the summary stopped at `created` after a
client parameter error. All 22 input files on REANA matched their
staged byte lengths. The same workflow `om26-c3n30aceeac9edebt-balance.1`
then started with caching off, verified every input hash on the
worker and returned status zero. Its [receipt](evidence/balance-receipt.json)
and all ten underlying measurement IDs are retained.
