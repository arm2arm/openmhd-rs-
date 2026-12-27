# B-FIT failure export schema

**Prospective schema checks only.** This addresses item 2 of
`19aa178f:benchmarks/galaxy/bounded-mhd/FIT_CONTROLS_REVIEW.md`.
The original [owner comparison](../fit-comparison/owners.py) checks the
rejection's root inventory but could overlook a map in an attempt. For
example, adding `data.attempts[0].K` on `support-cap-A` must now fail
with `keys:data.attempts[0]`. No part of either frozen tree changes.

## Interface and trust boundary

From this directory use [schema.py](schema.py) with the standard library.

```python
from schema import check
report = check(case, index_bytes, reference_bytes, export_bytes)
```

Supply the exact case-sensitive registry key, original B-FIT index bytes,
the original case's `reference.json` bytes including the final LF, and
the **unmodified** candidate JSON bytes. Never pass a decoded, filtered
or reserialized export. The same candidate digest must reach the numerical
comparison. A schema mismatch raises `Rejected`. Any other exception,
missing report or nonzero exit is also a failed job.

| Required input | SHA-256 |
| --- | --- |
| [fit/cases.json](../fit/cases.json) | `1bb281816f4807683f65a50d19dde58e42672b25d187c616114d602feb723cb2` |
| `19aa178f:benchmarks/galaxy/bounded-mhd/records/B-FIT.json` | `a74d3767f09f02fd8c8191ef70b738b3c51906d428b9964a604892ab504f7f72` |
| Corresponding B-FIT.tar.xz for external staging | `3eeb5293cb310e10be49a66260d9218aabfc977deb0c13cc5d543e0bbf2a4a28` |
| Original fit manifest carried by the wrapper | `4b4a48cd01d5ed91272d2bdf36b4d6ba0e5925c0d01897bceeb4fc05737f1400` |

The registry selects the 31 B-FIT cases whose expectation is neither
`map` nor `admissible`. These comprise six empty-space diagnoses, 18
graph or geometry failures and seven algebra or decision failures.
Use the indexed verdict and reference digest at
`cases["om-fit-4b4a48cd-" + case.lower() + ".1"]` (entries 0 and 1).
Verify the bytes before using any reference keys. Some cases intentionally
share identical reference bytes. Bind the exact wrapper case separately.
Every successful map, admissible control and B-ADJOINT case is out of
scope and fails this entry point at `case.scope`. The caller must route
by the frozen registry, never by the candidate verdict.

The root has exactly `case,manifest,data`. The report contains `case`,
`verdict`, `reference_sha256`, `candidate_sha256` and status
`rejection-schema-only`. The command also records action, ID and preflight
receipt digest. A pass establishes only the following structural properties.

- Reject duplicate decoded keys everywhere, including escaped aliases.
  Require the reference's exact keys at **every** object and every list
  length in order. Only `data.raw_L`, `data.null` and
  `data.constraints.{null,shifted}` may be omitted where present.
  Supplied annotations must match the pinned JSON trees exactly. Omit
  them if the exporter does not carry the original literal representation.
- Require typed identity for all other metadata, including IDs, dependency
  dictionaries, ranks, scores, signs, permutations, reasons and verdicts.
  On thin graphs the outer verdict is `BoundaryResolutionUnresolved`,
  the attempt reason is `condition` and the audit verdict is `rank-ratio`.
  Early diameter and opposite-wall failures contain only verdict and reason.
  No physical output or extra diagnostics can be attached at any depth.
- M, W_squared, R, Z and scales use the reference shapes. Leaves must be
  JSON integers or finite numbers, decimal strings or integer fractions
  with a positive denominator. Reject booleans, objects, encoded JSON,
  nonfinite bare numbers and nonzero bare floats rounded to zero. Require
  exact zeros below R's diagonal. Only a pinned empty-space rejection
  carries `diagnostic_zero_K`, with exactly its reference rows and columns
  and every entry exactly zero. Check decimal tokens and fraction numerators
  before rounding. A physical K remains forbidden even when zero.
- For every completed QR factor require exactly the additional
  [proof keys](../fit-comparison/README.md#qr-proof-records) from its
  reference dimensions. Require every proof, κ, ρ and scale interval to
  be two ordered finite decimal strings. The zero-scale factor has only a
  verdict. The four unresolved decision injections have only a verdict
  at the data root.

## Prospective REANA jobs

Use the reviewed source commit, clean read-only inputs, original reference
image and CPython 3.11.6. Keep one CPU, one thread including native
libraries, 4 GiB and 900 seconds per workflow. Run from `fit-export/`
with the sibling `fit/cases.json` intact. Stage the reviewed index as
`B-FIT.json`. Give each job a fresh output directory. Review and pin
source bytes independently before the first job.

1. Run one schema preflight after the original reference prerequisites.
   Pin the successful `pilot/receipt.json` externally. It records Python,
   source and input digests, all case pins and every control ID with its
   target and exact expected result. Every dependent job recomputes it
   and requires byte identity and the external digest.

   ```sh
   python3 -B jobs.py preflight B-FIT.json pilot
   ```

2. Submit the 76 receipt control IDs concurrently, one workflow each.
   Stage the indicated member `CASE/reference.json` as `reference.json`
   in each job. Use that exact ID for `ID` below.

   ```sh
   python3 -B jobs.py control B-FIT.json "$ID" reference.json pilot/receipt.json "$PILOT_SHA256" out
   ```

   All 31 `pass-CASE` controls require a serialized reference-copy fixture
   to pass. The [45 additional controls](controls.json) each give
   `[case, expected, operation, path, value]`. Three pass after omitting
   optional annotations or supplying rational zero. The other 42 require
   the exact named rejection. For example, `cap-duplicate-escaped` requires
   `json.duplicate`, `thin-proof-extra` requires
   `keys:data.attempts[0].audit.fit.proof`, `zero-nonzero` requires
   `nonzero:data.diagnostic_zero_K[0][0]` and `cap-wrong-reference`
   requires `reference.digest` after appending one LF to the reference.

   Every baseline goes through the ordinary bytes API before mutation.
   The fixture builder supplies structural placeholder pairs `["1","1"]`
   for the two 3 × 2 constraint factors and the 12 × 10 or 36 × 30 thin
   factors. They exercise the inventory only and cannot serve as numerical
   witnesses. The candidate path never fills in a field. Archive
   `baseline.json`, `tested.json`, any `wrong-reference.json` and
   `report.json`. Require `schema-control-only`, the exact baseline
   case and hashes, matching expected and observed labels and successful
   completion of every workflow. A different failure cannot substitute.

3. After independent review of those controls and the candidate exporter,
   check the 31 real rejection exports, one workflow per case, ready jobs
   concurrently. For example, with the matching capacity reference use

   ```sh
   python3 -B jobs.py check B-FIT.json support-cap-A reference.json pilot/receipt.json "$PILOT_SHA256" candidate.json out
   ```

Retain source, packet, wrapper, image, workflow status, resources, raw
inputs, outputs and failures. Independently establish build and wrapper
provenance, plan epochs and the actual failure path. This schema cannot
detect an internal map that was never serialized or establish the meaning
of an otherwise valid numeric array. It does not evaluate intervals,
enclosures, tolerances or candidate agreement. Require the original
[comparison policy](../fit-comparison/README.md) on all 225 B-FIT cases,
including these same rejection bytes and the original input and result
bindings. Keep every [frozen gate](../fit/freeze.json), reverse-order
dependency and external acceptance decision separate.
