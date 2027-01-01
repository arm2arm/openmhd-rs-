# Reproduce the transported-mass comparison

The [receipts](evidence/receipts.json) identify REANA workflow names,
run numbers including restarts, working directories, SHA-256 digests,
commands and the pinned image. Calculations, compilation, tests and
compression run on REANA. Staging uses uncompressed tar archives.
All numerical libraries use one thread each. The two evolutions have
16 Rayon threads each. Do not mix the diagnostic executable or its
checkpoints with the production trajectories.

## From the committed records

For each mass resolution the reduction combines the eight-group
profiles, original and modified energy histories and the modified
binary digest. The final script checks the original per-pair
measurements and shared ID digests before taking any differences.

```sh
d=benchmarks/cosmology/formation-history/host/matched/ancestry/native/epoch7
mkdir -p results
work=$(mktemp -d "$PWD/results/transport-work.XXXXXX")
prefix=om-work-$(date -u +%s)
for side in 32 64
do
    (
        key=response-$side
        python3 -B "$d/stage.py" "$key" "$work/$key" || exit 1
        cd "$work/$key" || exit 1
        reana-client run -w "$prefix-$key" -o CACHE=off
    ) &
done
wait
```

Check each run number and status. Require a finished workflow, the
expected output digest printed after `Verified` and the same SHA-256
for the downloaded `result.json` as for `evidence/response-SIDE.json`.
This replay requires neither solver binaries nor reference snapshots.

## From the existing checkpoints

For the unmodified budget check, link the earlier completed native
working directory as `donor` per [prior replay instructions](../REPLAY.md).
Use [budget.py](budget.py) with `opening.py`, `audit.py` and `fields.py`
from [the original energy check](../../debt/), `measure.py` and
`lineage.py` from [ancestry](../../../), and the repository's
`scripts/cosmic_groups.py`. Use the original energy opening report
as `initial.json`, the earlier 007 reference report and map
`view-7-SIDE.json` and `view-7-SIDE.gz` as `view.json` and `view.gz`,
and `target-7.json` as `target.json`. Run `python3 -Bu budget.py`
once per trajectory. Verify all six frames and both energy accounts
before the modified runs.

The [build report](evidence/build-work.json) records the release,
compiler, locked commands, profile, source delta and binary digests.
Use the archive in the original build workflow
`om26-uv-9cfae10acd-root.1.2`, input `ids-f1e4281f2d.tar`.
Check its SHA-256 against
`8c910ca982d6942844e2eeb72d18b01ed9ceb3157ccca2b5c574ffd7b291afe5`.
In the extracted build driver, immediately before unpacking the
registry and after extracting the original source delta, insert the
two indented lines below. The patched driver and complete inputs also
remain in the diagnostic build directory listed in the receipts.

```python
    from suppress import suppress
    record["gravity_test"] = suppress(remote.SOURCE)
```

Include the [single edit](suppress.py) and the modified `build.py`
hashes in the plan's driver map. Set memory to 8 GiB. Serialize
`build-input.json` as sorted two-space JSON with a trailing newline.
Use the four-CPU build command and verify each command, the file
hashes and the recorded toolchain. The root workspace test command
compiles tests only. Run each of the eight listed `cosmic_ids`
methods independently on the release test executable with
`--exact METHOD --nocapture`, one CPU and 2 GiB. Require one pass,
no failures per job, and the previous six fixture digests in
`three_ranks_match_serial`. The control reports contain the method
names and original fixture references.

For each matched case use a fresh working directory with the original
`opening.bin`, the checked diagnostic `build.json` and `solver.gz`,
the budget inputs above and all files in the suppressed run's
input list. The [native identity module](../../opening.py) becomes
`origin.py` so that `opening.py` still names the energy module.
Use the original `radial-native-SIDE.json` as `fixed.json`.
The site and centre readers are `gas-box/judge.py` and
`gas-box/arepo/compare.py`. Run `python3 -Bu experiment.py SIDE`.
Keep the eight snapshot pairs in each private `box` directory and
the intermediate `measurements.json` before computing the profiles.
Check the recorded IDs and conserved fields independently of timings.
The test removes one work term in nonmagnetic flow. It leaves the
deferred energy field active and unchanged in the energy account.
