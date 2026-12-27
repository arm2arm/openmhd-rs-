# Independent review of failed B-FIT retries

27 December 2026 UTC. I inspected Git source and archived evidence at
`b0b1b9e673fbe450c56bc7aacb095eb4882f8a01`. I ran no project code,
tests, builds, preflight or workflows.

**No source blocker to a separate retry preflight and 36 isolated
controls.** The proposed guard closes the six failed subtrees identified
in [FIT_EXPORT_REVIEW](FIT_EXPORT_REVIEW.md). The [registered sequence](fit-retries/README.md#prospective-reana-sequence)
requires verification of the earlier rejection-schema evidence first.
This revision contains the original B-FIT receipts and the schema source
review, but no results for that schema's preflight and 76 controls.
Verify those separately before starting. Pin the successful retry
preflight receipt before releasing any of the 36 jobs. Candidate
comparison and acceptance remain open.

## What the archive requires

Of 225 B-FIT references, 185 maps used one attempt, two used two and
two used three. The other cases are 31 final rejections and five
admissible controls. I checked the four retry references against the
[registered hashes](fit-retries/README.md#exact-routing), the registry,
the index and the archive. For each, the input names the correct field
and graph and cites preflight SHA-256
`67683f55aceb56455b547e30d086a95da10a8e395cc5c489cee565cdaaf132d1`.
The input and reference digests agree with the `reference-only` result.
The indexed reference and receipt hashes match the members and all four
receipts end in `complete`.

| Graph and failed index | Rings, radius/h | Ordered IDs | A design | phi design |
|---|---|---|---|---|
| ring4, 0 | 2, 4 | 0,1,2,4,5,6,7,8,9,10 | 30 × 30 | 10 × 10 |
| ring6, 0 | 2, 4 | 0,1,2,6,7,8,9,10 | 24 × 30 | 8 × 10 |
| ring6, 1 | 4, 6 | 0,1,2,3,4,6,7,8,9,10 | 30 × 30 | 10 × 10 |

These are six `surplus` failures, each with a flat weight vector as
long as the row count. The unconstrained P2 designs need 30 + 6 rows
for A and 10 + 2 for phi. Both graphs finish with owners 0 through 11,
36 or 12 rows, rank 30 or 10 and an admissible audit. Owner 11 lies
exactly on the last radius, 6 or 8. Owner 12 lies just outside it
and 13 needs another hop. This agrees with the inclusive
[support rule](fit/fit.py#L48-L88) and [graphs](fit/support.json).

[guard.py](fit-retries/guard.py#L29-L86) fixes the failed slots before
reading the export. It checks the reference digest, wrapper, case, fit
manifest, map verdict, list length and typed rings, radius and ordered
IDs at every position. Deleting a reason cannot promote a failed slot.
The [pinned walk](fit-export/schema.py#L112-L158) requires exactly
`M,W_squared,ids,radius,reason,rings` there. No optional fields apply.
Shapes, numeric leaves and the exact reason are mandatory. The terminal
slot forbids a reason. The previously missed `support-ring6-A` insertion
`data.attempts[1].K` now reaches `keys:data.attempts[1]`.

## Control review

| Case | Copies | Other passes | Named rejections | Total |
|---|---:|---:|---:|---:|
| support-ring4-A | 1 | 1 | 6 | 8 |
| support-ring4-phi | 1 | 0 | 6 | 7 |
| support-ring6-A | 1 | 0 | 10 | 11 |
| support-ring6-phi | 1 | 1 | 8 | 10 |
| Total | 4 | 2 | 30 | 36 |

I traced the [32 explicit controls](fit-retries/controls.json) and four
generated copies. No IDs collide. Both positive substitutions change the
archived string `"1"` to integer `1` in M or `"1/1"` in the weight.
Each failed slot has its own K insertion. Those six insertions, a hidden
cache and missing M give eight key failures. Seven identity errors include
the boolean owner, both swaps and the terminal owner. Four shape errors
cover the design, weights and attempt count. Three number errors cover
an encoded map, boolean and object. The remaining eight reject a final
reason, wrong wrapper case, manifest, verdict, scope, reference digest,
duplicate key or nonfinite token.

The raw targets `"rings":4` and `"rings":2` each occur once in their
respective references.
The escaped alias decodes to the same `rings` key, and NaN reaches
`json.range` before identity checks. Rescoping to `support-ring2-A`
and appending LF to the reference intentionally preserve candidate bytes.
[jobs.py](fit-retries/jobs.py#L59-L83) requires a canonical reference
round trip, a successful untouched baseline and a changed input tuple
for every mutation. Only the tested call can supply the named rejection.
The fixture keeps the original terminal map and audit without generating
candidate proofs.

## Pins and scope

Only the four files in tree `91761c9265078bd28a7a83a3a9b0682c7153c2c9`
were added. The fit, comparison and rejection-schema trees and the
registry, fit manifest, B-FIT index and archive digests match the
[prior review](FIT_EXPORT_REVIEW.md#scope-and-input-bindings).

| Reviewed file | SHA-256 |
|---|---|
| fit-retries/guard.py | `25b7252f1ce5c9918a47e4388f7c5cf4fdee31a1ab8f8065458a9751598adc1e` |
| fit-retries/jobs.py | `94f1ef15f88048d15b5cdcf01c0c163a234bd924682899430aeaa03db5da3b39` |
| fit-retries/controls.json | `5c5163aaa3c0f63c526ae622ca81fa353676ec7f7ce7007fbed3cfc4ba4f3049` |
| fit-retries/README.md | `ac94c8f0c00d4cc4de42805bfac0b2421487710e427676c9e530b6b880dba499` |
| fit-export/schema.py | `555017d93d504aaf6abc40d4ff6a13f5eb905eda39f4044a86aac95d86839b61` |

The guard loads the same checker bytes it hashes. The retry preflight
records its own sources and Python version and derives routes from the
pinned registry and index. Check those recorded values externally. Use
the original image, CPython 3.11.6, a clean read-only tree and import
path without stale bytecode. Verify the archive before staging each
original member including LF. Dependent jobs require identical regenerated
receipt bytes and the external digest. Submit ready controls concurrently,
one REANA workflow per ID, one CPU and thread, 4 GiB and 900 s each.
Retain the packet, wrapper, resources, completion evidence, inputs,
baseline, tested bytes, changed reference when applicable and reports.
Reconcile all IDs, actions, hashes and labels under `retry-control-only`.

The guard closes only failed attempt objects. Extra fields on successful
data or the terminal trial, such as a separate `data.retry_cache`, could
still carry an unchecked copy. Review the compiled exporter and internal
failure types for such channels. A `retry-schema-only` report cannot
establish numerical values or even the existence of the terminal map.
Match both candidate and reference digests to the [numerical report](fit-comparison/reduce.py#L210-L249)
for the same case and original input and result. Preserve all 225
comparisons, the 31 final-rejection checks, QR proofs, numerical limits,
reverse peers, provenance and separate B-ADJOINT prerequisites.
