# M5 scientific release decision

26 December 2026 UTC · [m5-science-v1](https://github.com/arm2arm/openmhd-rs-/tree/m5-science-v1) · [Scientific report and reproduction commands](../benchmarks/m5/README.md) · [Methods and limitations](CORE_SOLVER_LIMITS.md)

The owner-delegated Codex coordinator accepts M5 for the documented M0–M5
source and validation evidence. All eleven core benchmark families have
public configurations, quantitative comparisons and repeatable reports.
The individual decisions and their limits stand. A checklist closure does
not extend the 2.5D reference to general 3D motion, certify all divergence
operators or qualify a production galaxy, disc or cosmology calculation.

## Artifact verified

| Identity | Value |
| --- | --- |
| Annotated tag object | `1a05b335e4277f9cbb14215e52cf6c25fc5beaad` |
| Commit on main | [`2c8be87f087f11002d9057f60e3e26d896eb662f`](https://github.com/arm2arm/openmhd-rs-/commit/2c8be87f087f11002d9057f60e3e26d896eb662f) |
| Git tree | `00d889dbcb031f152873f014be6c9e83d8c13cb4` |
| Manifest SHA-256 | `1231edcc00f27dcd2cd0e082d76770b5ccc52a9e246e641f6035214ab0f9a229` |
| Unprefixed Git tar export | 15,755 files, 4,601,133,283 bytes of file content |
| Reviewed pins | [104 files](../benchmarks/m5/notices.sha256), including the four active lockfiles and 131 distinct registry packages |

The [candidate](https://github.com/arm2arm/openmhd-rs-/pull/462), merge
and remote tag resolve to identical trees. A separate Codex AI reviewer
reproduced the final candidate `df9c0247` from its extracted archive,
independently matched the manifest, notices and exclusions, and confirmed
the corrected C03 units, divergence definitions and M4 pilot disclosures.
The reviewer supported release subject to CI and verification of the tag.
This was AI review. There was no independent human peer review.

The coordinator repeated the export audit, recursive payload inspection and
offline replay after merging, compared the remote tag object and peeled commit,
and verified the tag's export against the merge manifest. The scan inspected
151,714 streams including 2,580 tar and 600 ZIP containers. The 44 original
receipts containing native executables remain in Git and are excluded from
the source archive. The [MIT grant](../LICENSE), [third-party notices](../THIRD_PARTY.md),
Athena++ license, backend supplements and [citation](../CITATION.cff) are
present. There is no binary, installer, vendored dependency or runtime release.

## Reproduction results

[Linux CI](https://github.com/arm2arm/openmhd-rs-/actions/runs/51937020897)
passed all jobs. The 120 general and ten machine-specific replays passed with
no skips. Locally, 148 table commands agreed, 32 CI helper tests passed, and
the Rust workspace passed 1,374 tests with 32 ignored. Formatting and strict
Clippy passed. [Scheduled tests](M5_GEOMETRY_RELEASE.md) cover ten of the
ignored geometry tests.

The Mac also ran the broader development archive suite. The independent
dense fit for `transport-mixed-8` took 73 iterations against the 72 in
the trace, including with one Accelerate thread. The other 119 general
checks passed. The [unchanged check](../benchmarks/m4/adaptation/volume/grid/check_grid.py)
passed under the pinned Linux configuration. The cause of the one-iteration
difference remains open. The portable scientific report reproduced on both
platforms. The release preserves the [reported failures](../benchmarks/m5/README.md#limits-on-a-magnetic-interpretation)
and sets no new physical tolerance.
