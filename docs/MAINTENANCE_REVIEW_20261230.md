# Repository and workflow review on 30 December 2026

[Issue #488](https://github.com/arm2arm/openmhd-rs-/issues/488) was
checked against the published refs at 12:57 UTC, with
[main at 3fd937475](https://github.com/arm2arm/openmhd-rs-/commit/3fd9374759a7c6e34bb52ccb0d95e339ff80804e).
No job was cancelled and no branch, worktree or user file was
removed by this review.

## Which results are already safe?

The 200 Myr isolated galaxy study reached main in [PR #511](https://github.com/arm2arm/openmhd-rs-/pull/511).
The [measurements](../benchmarks/galaxy/wind-isolated/README.md)
match the directory in `6ddc69191` exactly. The former
`arm2arm/c3-galaxy` ref is absent locally and remotely.

| Checkout mentioned in the issue | Evidence at review |
| --- | --- |
| C1 periodic source | All three modified files match the same paths in `backup/c1-periodic-box` at `b91e6d07d`. Keep the backup until its differences from main are resolved. |
| Gas peer cut | Two scripts and three archived inputs match main byte for byte. |
| Older Alfvén checkout | Both slide decks match main. Its modified prompt file contains 365 added lines. Two nonempty lines have no exact text match in main. Preserve the file for reconciliation. |
| Unstructured Evrard collapse | The registered checkout is clean. Its published branch still has unique history. |
| Gas blob movie and opus disc | Neither checkout name is present in the worktree registry. The remote still contains `backup/gas-blob-frames` at `e7de9be64`. A missing registration gives no evidence about files outside Git. |

The file checks compared Git object IDs at the same relative
path. They exclude ignored files and do not establish that a
checkout is disposable.

## Published branch history

GitHub and `git ls-remote --heads origin` listed 34 heads, including
main. Nine branch tips were already ancestors of main at this
snapshot. The following table records names only. Check current
tips and active work before any branch operation.

| Namespace | Tips already in main |
| --- | --- |
| `arm2arm/` | `backlog-105-local-drift` |
| `opus/` | `angle-steering`, `cold-cells`, `faster-sheet`, `magnetic-damping`, `magnetic-heat`, `magnetic-shock`, `sheet-results`, `stratified-turbulence` |

The following older refs from #488 still had commits outside
main. None of their exact tips was reachable from another published
branch in this snapshot. This ancestry check cannot detect work
reapplied as a squash, patch or rewrite.

| Published ref | Tip | Commits outside main |
| --- | --- | ---: |
| `arm2arm/c1-periodic-dark-matter` | `f2ebfd38a` | 6 |
| `arm2arm/ci-speedup-docs-probe` | `6f495cc54` | 2 |
| `arm2arm/ci-speedup-profile-probe` | `1542154f1` | 1 |
| `arm2arm/mhd-dual-energy-stationary-sweeps` | `01ff8abe2` | 2 |
| `arm2arm/mhd-local-steps` | `aaf0eafd9` | 30 |
| `arm2arm/newton-indexed-geometry` | `63a66d279` | 30 |
| `arm2arm/newton-slurm-workflows` | `beecefd39` | 9 |
| `codex/profile-gravity-block` | `7888363ba` | 1 |
| `feature/m2c-dyadic-face-contact` | `29d46133b` | 4 |
| `feature/m2c-integrated-face-exchange` | `eb5757af4` | 4 |
| `feature/m2c-magnetic-energy-partition` | `dd26f8072` | 11 |
| `perf/serial-check-timing` | `4ec9233eb` | 2 |
| `visualization/gravity-encounter` | `b954a518d` | 5 |

## Compute services

The [earlier workflow update](https://github.com/arm2arm/openmhd-rs-/issues/488#issuecomment-8188259776)
records the seven required replacements. The issue still flags
three obsolete jobs for administrator cleanup. The Slurm file
count in the issue is a historical observation. This repository
review did not measure the current cluster quota or alter storage.
