# MPI and steering compatibility controls, 30 December 2026 UTC

Before execution. Reuse the [registered 16³ fixture](../FIXTURE.md)
from 03e3d117d and the [serial digests](../controls.json). Pin the local
steering branch at 66c498447. Use exported source trees only. For the
combination take that steering tree and overlay the four Rust files of
the sidecar change relative to f9f670a61, using a three-way file merge
for the shared driver. Require no conflict. Use locked offline release
builds, same profile and target as [before](../REPLAY.md), native
`cosmic-box-mpi` from its separate Cargo workspace with MPICH 5.0.3.
Format and strict targeted Clippy before running. Every independent
case gets its own concurrent REANA workflow. Use one Rayon worker per
rank and one math thread, six CPUs and 4 GiB for three ranks, four CPUs
and 4 GiB for two, one CPU and 2 GiB for serial. Timeout 600 s per case.
No production run or new physics criterion.

1. Preflight MPICH on one pod with three distinct ranks and an all-reduce.
   Probe the original combination on three ranks with the old `gas`
   marker, `gas-collapsing --dark-ids` and no step. Static inspection
   predicts an argument error. If confirmed, support the explicit names
   only where the driver implements those motions. Preserve rejection
   of tracked restarts without the option and of motion changes.
2. Require the existing motion tests on both driver trees. On three MPI
   ranks require clean no-step restore in each valid mode and prompt
   nonzero exit with the intended error (no timeout, no new output or
   altered checkpoint) for missing or damaged mapping, wrong motion and
   dropped opt-in on the combined legacy path. Use the original `gas`
   marker for collapsing and `gas-angled` for angled. The latter is a
   separate synthetic start from identical step-63 bytes. No physical
   step has been taken yet. Never change a marker after stepping.
3. After successful preflight, run the single step to 0.0157 (sort at
   step 64) on three real MPI ranks, both default and tracked. Compare
   original motion on this branch, explicit `gas-collapsing` on the
   combination, and new default `gas` on the combination. For angled
   also run the untouched steering binary untracked and combined serial
   tracked. For collapsing use the archived original and tracked serial
   pair. Require all native snapshots and restarts within each motion
   to match byte for byte, and likewise all tracked companions. No
   sidecars in defaults. Check all tracked files with the independent
   analysis reader. Do not equate different motions.
4. Only after matching, resume the three-rank tracked checkpoints with
   two ranks to 0.0158 and compare with independent tracked serial
   continuations, again requiring identical native and companion bytes.
   Use the explicit `gas-angled` alias on MPI resume. Check rank-labelled
   completion and native clocks. Stop the dependent chain on failure.
   No extension to multi-node scaling or historical identification.
