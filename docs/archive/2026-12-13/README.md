# Anonymized research history, 13 December 2026

This archive preserves 64 local changes across five branches. The
[commit index](commits.tsv) lists the original local labels and UTC dates
in replay order. The cloud and Evrard experiments share one branch history.
Local labels identify scientific snapshots. GitHub commit IDs differ because
the public copies use a project identity and have a new parent chain.

| Scope | Changes | Public record |
| --- | ---: | --- |
| Project requests and two review requests | 4 | [Request history](../../../prompt.md) and [dated reports](../../reports/) |
| Stationary sweep prototype | 2 | [Source comparison](../../../benchmarks/m2/c03/stationary-sweeps/) |
| Fixed 64³ vortex controls | 29 | [Comparison against the 13 frozen checks](../../../benchmarks/m2/c03/issue105/pr97/verified-endpoints/) |
| Moving gas cloud | 14 | [Distinct half-time and full-time results](../../../benchmarks/gravity/gas-blob-moving-100/ARCHIVE.md) |
| Unstructured gas pilot | 15 | [Indexed pilot, limits and recovery](../../../benchmarks/gravity/gas-blob-evrard/ARCHIVE.md) |

## Scope of the public copies

Each public commit corresponds to one local change. The index also records
changes that had already reached the project log. The recovered requests
are consolidated in UTC order in the final revision. The dated reports
and uncommitted seven-hour proposal accompany the corresponding work.
The latter remains an unevaluated proposal. Historical solver changes
are portable patches on their original bases. None changes the current
Rust implementation. Earlier failures and the disputed visualization
remain unresolved where the benchmark reports say so.

Names of local accounts, hosts, private directories and service identifiers
were replaced throughout the new history. Repeated workflow identifiers
use consistent `run-ref-` labels. Public project links, scientific cell IDs
and published source labels are preserved. The image registry in recorded
workflows uses the reserved `.invalid` domain. Historical Slurm replacement
commands are disabled and stored as text. No job was scheduled for this
archive.

## Check the archived data

Run the following command at the repository root to verify the public
snapshot, including the redacted logs and manifests.

```sh
sha256sum -c docs/archive/2026-12-13/SHA256SUMS
```

[SHA256SUMS](SHA256SUMS) covers the archived packets and reports as
published. The evolving project log is excluded. Historical checksums
inside the packets identify original inputs and outputs. A redacted
record can therefore differ from its historical checksum. Original
private inputs are required for checks that bind the exact historical
workflow or runner. Keep those checks intact when evaluating a future
run. The public archive cannot authorize or resume a job.
