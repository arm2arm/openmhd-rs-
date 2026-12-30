# Linux build verification on REANA

30 December 2026 UTC · [Staging and execution](../../../../docs/REANA.md#linux-builds-on-reana) · [Build records](builds.json) · [Control records](controls.json)

The workspace and the standalone MPI application built in independent
REANA workflows. Both used commit `01d13a012`, Rust 1.101.0 and four
Cargo jobs. Each requested four CPUs and 16 GiB. Both workers reported
16 visible processors, no CPU quota in `cpu.max` and a 16 GiB memory
limit. Visibility does not guarantee a dedicated processor count.

| Workflow | Locked packages | Formatting | Clippy | Output |
| --- | ---: | --- | --- | --- |
| `om26-linux30-01d13a012-root.1` | 85 | 3.06 s | 47.35 s | 115 workspace test programs compiled in 801.39 s |
| `om26-linux30-01d13a012-mpi.1` | 111 | 3.23 s | 55.08 s | `cosmic-box-mpi` built in 244.28 s |

The times measure the individual commands inside the workflow. They
exclude queuing, upload, package installation and verification. The
workspace command used `--no-run`. The two builds did not execute
the workspace tests or advance a simulation.

The release job used MPICH 5.0.3 and libclang 18.1.1. The Linux dynamic
linker found the MPI library and all other dependencies. The downloaded
executable has SHA-256 `e570eaf9f8dbc9a992dfe50db399d2f41646240958172ad6f1a9a006ef65149e`. This is a new build.
Existing restart chains retain their original executable and runtime.

## How to verify

1. Compare the plan checksum in the launch command with the digest
   of `build-input.json`. Check the recorded Git revision and the
   SHA-256 of every archive after joining its parts in order.
2. Retrieve `build.json` from the exact workflow named in the table.
   Match its digest against the final workflow log. Check each command's
   exit code and its `build-N.log` digest. The public summary replaces
   the private workspace prefix in the linker argument with `<source>`
   and identifies the image by digest. The recorded receipt checksum
   covers the original unmodified JSON.
3. For the MPI workflow compare the program digest against the solver
   entry in the receipt. Retain the matching MPI runtime. A rebuilt
   binary must pass the relevant physics controls before reuse.

All 13 Python checks at `c7aa40acb` ran separately with one CPU and
1 GiB each. Each receipt records source checksums, visible resources,
one named test and the digest of its output. The [five new checks](../../../../scripts/test_linux_build.py)
exercise clean source selection, the separate MPI lock, changed sources,
bad registry checksums and invalid target names. The [eight existing
checks](../../../../scripts/test_reana.py) cover source packaging and
verified downloads. No job needed a local compiler.
