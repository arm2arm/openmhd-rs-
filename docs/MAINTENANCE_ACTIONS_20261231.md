# Maintenance actions on 31 December 2026

Follow-up to [issue #488](https://github.com/arm2arm/openmhd-rs-/issues/488)
and the [30 December repository review](MAINTENANCE_REVIEW_20261230.md).
All observations below were taken directly from the services named.

## REANA workflows

`reana-client stop` still refused all three obsolete workflows with
"Workflow ... is not running." The authenticated `reana-client delete`
succeeded for each, and none of the three appears in `reana-client list`
afterwards:

- `oc3-lfrpair7f01c6e-kinetic`
- `om-wall-run-cd6c23e-minus-xp-0`
- `om-aux-6e718766-stale-chart-sha256`

## Slurm cluster file quota

`lfs quota -u arm2arm /lustre` measured **9,831,581 files** against the
**10,000,000** file quota before cleanup and **9,657,876 files** afterwards
(73,511,777,296 KB of the 90,000,000,000 KB block quota). This frees
173,705 file slots and leaves 342,124 below the limit.

Finished OpenMHD run staging directories on `/lustre/arm2arm` were packed
into tarballs and the originals removed after the non-directory member
count matched the source tree: `openmhd-slurm-20261204.cMAsMrnC`
(105,926 entries, 58.6 GB tar), all `opus-m2*`, `opus-tpm*`, `m4-*` and
`c03-issue105*` runs. The largest tar was re-counted after creation
(105,926 members). No other directory on the account was touched.

## Branch archival

Thirteen older unmerged branches were archived as annotated tags and the
remote branch refs deleted. Each tag was checked against the branch tip
before deletion:

| Archived tag | Tip |
| --- | --- |
| `archive/arm2arm-newton-indexed-geometry` | `63a66d279` |
| `archive/arm2arm-newton-slurm-workflows` | `beecefd39` |
| `archive/arm2arm-mhd-local-steps` | `aaf0eafd9` |
| `archive/arm2arm-mhd-dual-energy-stationary-sweeps` | `01ff8abe2` |
| `archive/codex-profile-gravity-block` | `7888363ba` |
| `archive/arm2arm-c1-periodic-dark-matter` | `f2ebfd38a` |
| `archive/perf-serial-check-timing` | `4ec9233eb` |
| `archive/visualization-gravity-encounter` | `b954a518d` |
| `archive/arm2arm-ci-speedup-docs-probe` | `6f495cc54` |
| `archive/arm2arm-ci-speedup-profile-probe` | `1542154f1` |
| `archive/feature-m2c-dyadic-face-contact` | `29d46133b` |
| `archive/feature-m2c-integrated-face-exchange` | `eb5757af4` |
| `archive/feature-m2c-magnetic-energy-partition` | `dd26f8072` |

`sync/c1-fused-reference` was already absent. `arm2arm/c3-galaxy` was
merged in PR #511 and its 14 measurement files are in `6ddc69191`.

## Still open

Local worktrees keep their uncommitted files (C1 periodic source,
`gas-peer-cut`, the older Alfvén slides and the remaining listed
checkouts); the 30 December review records their evidence. The
`backup/c1-periodic-box` ref is retained until the three C1 source files
are reconciled.
