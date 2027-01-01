# Reproducing the a ≈ 0.4 comparison

Use the [workflow receipts](evidence/receipts.json). Each contains
the exact REANA name and run number, working directory, timestamps,
command, input hashes, image digest, CPU and memory request, workflow
digest and result hash. A run number may contain a dot. Keep the
whole string. The identifier is the name, a dot and that string.
All analysis runs on REANA with the pinned image in
[remote.py](../../../../../../../../reana/remote.py). The workstation
only stages uncompressed bytes, submits jobs and checks receipts.

## From the saved maps and inventories

Stage a fresh folder for each command from the repository root.
Use the same Python tar format as the original client. The
[staging script](stage.py) checks the input files and generated
specification against the recorded hashes before writing the folder.
It does not read the binary solver or unpack any map.

```sh
d=benchmarks/cosmology/formation-history/host/matched/ancestry/native/epoch7
mkdir -p results
work=$(mktemp -d "$PWD/results/epoch7.XXXXXX")
prefix=om-epoch7-$(date -u +%s)
stage_epoch7() {
    key=$1
    python3 -B "$d/stage.py" "$key" "$work/$key" --phase "$work" || return 1
    (cd "$work/$key" && reana-client run -w "$prefix-$key" -o CACHE=off)
}
stage_epoch7 test &
stage_epoch7 gas-test &
wait
```

Check the actual run number and status. Require a finished workflow,
the expected SHA-256 printed after `Verified` in the logs and the same
digest for the downloaded `result.json` and the corresponding file
in [evidence](evidence/). A successful submission is insufficient.

```sh
stage_epoch7 joint &
stage_epoch7 follow &
wait
```

After verifying the joint result, run `stage_epoch7 gas-summary`.
The last command uses that archived joint report and the four archived
gas inventories. For complete fixed-resolution comparisons download
`phase-7.gz` from the directory in each native and reference receipt.
In the temporary folder use names `native-7-32.phase.gz`,
`ref-7-32.phase.gz`, `native-7-64.phase.gz` and `ref-7-64.phase.gz`.
Run `stage_epoch7 same-32` and `stage_epoch7 same-64` concurrently.
The reader checks both compressed and uncompressed bytes.

## From original data on the workers

The [earlier replay guide](../REPLAY.md) locates the z = 10
trajectories and AREPO snapshots. Use a fresh directory per worker.
Stage each file listed under `plan.inputs` in the corresponding
`native-*.json` or `ref-*.json` report. The prior report becomes
`previous.json` and is the earlier `native-*.json` or `view-7-*.json`
from [the original evidence](../evidence/). The original native
`box` containing the donor restart pair and complete history sits
one level above the fresh directory. Preserve that input.

Serialize the report's `plan` object as sorted JSON with two spaces
per indent and one final newline into `plan.json`. Check its digest
against `plan_sha256`. With the recorded environment and resource
limits, run `python3 -Bu advance.py "$plan_sha256"` on each worker.
The script verifies the opening and all input hashes. The native
branch installs the prior binary, copies the donor and verifies a
zero-duration restart before advancing. Compare frame times, state
and companion hashes, end maps and diagnostics. Wall times can vary,
so a new simulation need not reproduce the result file byte for byte.

For the two seed extractions and four gas inventories, link the
matching completed working directory as `donor` in a fresh directory.
Stage the source modules identified by each receipt. Use
[the original position](../../../../dense/evidence/z4.json) as
`z4.json` for `python3 -Bu seed.py SIDE`. For
`python3 -Bu gas.py CODE SIDE` use the [gas-box reader](../../../../../../gas-box/judge.py)
and [AREPO reader](../../../../../../gas-box/arepo/compare.py).
CODE is native or ref. SIDE is 32 or 64. Use one CPU, 4 GiB,
900 seconds and one thread per numerical library. The local copies
of the group maps are the workers' `groups-7.gz` and `payload.gz`
for the endpoint and seed epochs respectively.

The first native 32³ gas analysis submission against the superseded
workflow version was rejected before a job started. REANA confirmed
no new run existed. The same analysis then used the latest workspace
version, checked the original donor and completed as run 1.3.
No evolution was repeated.

## Sensitivity to the choice of gas position and radius

Run [aperture.py](aperture.py) with the same four donor directories
and arguments as the gas measurements. Include the appropriate
`gas-CODE-SIDE.json` as `primary.json` alongside the source files in
each input receipt. Require a finished workflow, output hash and
exact primary inventory. The four saved extractions can also be used
directly with `stage_epoch7 sensitivity`. This last reduction uses the
archived gas summary to hold the eight selected pairs fixed.

## Common physical radii

Run `stage_epoch7 radial-check` for the eleven controls. To reproduce
the original eight controls use `radial-test` and the scripts at
`ca93b9c44`. That revision also produced both native extractions and
the two rejected AREPO inventories. The [audits](thermal_audit.py)
read the same HDF5 donors and the same primary gas reports. Run
`python3 -Bu thermal_audit.py ref SIDE` with the corresponding
receipt inputs. Require no negative stored energies and verify the
recorded exact zero counts. The current [reader](radial.py) adds
the direct HDF5 energy treatment for the two reference extractions.

Use `python3 -Bu radial.py CODE SIDE` on each worker. Supply the
same donor link and primary report as for the sensitivity analysis,
`gas-summary.json`, the saved native and reference endpoint JSON
and compressed group maps for that resolution, and the modules
identified by each input receipt. On reference workers also supply
`audit-ref-SIDE.json` as `audit.json`. The current native reader
retains the original positive-heat calculation. Use the same one-CPU,
4 GiB, 900 s single-thread settings. The four saved profile extractions
suffice for `stage_epoch7 profiles`. Check the hash of `profiles.svg`
against `figure_sha256` in the resulting comparison as well.
