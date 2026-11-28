# Restarting the periodic moving 3D MHD solver

An accepted smooth-step checkpoint contains the wrapped generator positions and integer windings, persistent cell IDs, prescribed velocities, cell-integrated gas state, centroid potential, cleaning scalar, mean field, EOS, reference velocity, field scale, original conservation totals, elapsed time, and the auxiliary origin and constant gauge offset. The file uses the shared little-endian, SHA-256-protected checkpoint envelope with a distinct 3D format version. The caller can attach scheduling metadata. File writes use an atomic replacement in the destination directory.

The reader checks the source and executable identities, constructs a fresh geometry epoch and rebuilds the numerical operators, auxiliary interpolation and accepted stage rates. It checks the original conservation budget and compares a digest of the reconstructed moving geometry trajectory, auxiliary root, magnetic field, timestep limit, cell rates and shared-face fluxes with the saved digest. A rejected next step leaves the restored accepted state available. This format covers the prescribed periodic single-process solver.

## Replaying a benchmark across processes

The existing `m2c-smooth-step` command accepts a checkpoint operation after the thread count. The step count in the first five arguments always denotes the complete trajectory. For example, these two independent invocations produce the output before and after step seven.

```sh
m2c-smooth-step advection deforming 16 0 4 1 --save-after 7 accepted.bin
m2c-smooth-step advection deforming 16 0 4 2 --resume-after 7 accepted.bin
```

The benchmark binds the field, motion, boost, resolution, total steps and split point to the checkpoint. A matching file can resume with a different number of Rayon threads. The prefix prints the initial state and completed stages. The suffix prints the remaining stages, both final per-cell transfer ledgers, the final state and gauge.

## Registered validation

Use a separate REANA workflow for each row. Run an uninterrupted trajectory and then two fresh processes joined only by the checkpoint file. Require the concatenated original stdout to match the uninterrupted stdout byte for byte, including the complete cell and stage inventories. Attempt a fourth process with inconsistent benchmark metadata and require the specific input rejection. Retain the checkpoint, every output and the actual binary and workflow identities.

| Field | Mesh motion | Planes per axis | Steps | Split after | Boost index | Threads, full / prefix / suffix |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| Force-free helix | Deforming | 4 | 16 | 7 | 0 | 2 / 1 / 2 |
| Alfvén wave | Deforming | 3 | 64 | 33 | 2 | 1 / 2 / 1 |
| Low-beta wave | Deforming | 4 | 16 | 11 | 1 | 2 / 2 / 1 |
| Uniform gas and field | Comoving | 3 | 16 | 5 | 0 | 1 / 1 / 2 |

Use two CPU threads and 4 GiB per replay. Submit each native regression independently with one CPU and 2 GiB. The native controls cover exact restart/stale-handle rejection, failed-timestep rollback, corrupt and foreign envelopes, and a valid outer checksum with a contradictory reconstruction witness. Other physical M2c gates are specified in [the moving-stage reference](MOVING_MHD_STAGE_SPEC.md).

## Measured results

All four split runs reproduced the uninterrupted output byte for byte, including every predictor, corrector, cell magnetic-energy ledger and final gauge. Each deliberately mismatched resume exited with the expected benchmark error. All 15 native regression workflows passed, including the four checkpoint-specific tests. The Rust 1.85.1 release build used source `a718ffe`. [Native measurements, executables and checkpoints](results/m2c_smooth_restart/measurements.tar.gz).

| Field | Cells | Steps before / after restart | Checkpoint bytes | Matching uncompressed output bytes |
| --- | ---: | ---: | ---: | ---: |
| Force-free helix | 64 | 7 / 9 | 10,770 | 148,003 |
| Boosted Alfvén wave | 27 | 33 / 31 | 4,850 | 115,377 |
| Low-beta wave | 64 | 11 / 5 | 10,770 | 147,448 |
| Uniform gas and field | 27 | 5 / 11 | 4,850 | 69,655 |

A separate REANA job verified the original build, per-case input and output hashes, ordered cells, both Heun stages and the checkpoint join in all four runs. The comparison covers the same executable and one- and two-thread layouts on smooth, prescribed periodic trajectories. [Per-test UUIDs, transcript hashes and case results](results/m2c_smooth_restart/summary.json) · [Independent replay receipt](results/m2c_smooth_restart/reduction.json).

The published comparison can be repeated offline.

```sh
python3 scripts/review_m2c_restart.py \
  docs/galaxy/results/m2c_smooth_restart/measurements.tar.gz /tmp/m2c-restart-summary.json
cmp /tmp/m2c-restart-summary.json docs/galaxy/results/m2c_smooth_restart/summary.json
```
