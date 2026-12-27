# Failed attempts in successful B-FIT retries

**Prospective structural guard, 27 December 2026.** The independent review
at `d8e74e9f:benchmarks/galaxy/bounded-mhd/FIT_EXPORT_REVIEW.md` found
six surplus failures before four successful graph fits. The original
[rejection schema](../fit-export/README.md) handles final rejections only.
The [numerical reducer](../fit-comparison/owners.py) can overlook extra
keys on an earlier trial. For example, an extra `data.attempts[1].K`
on `support-ring6-A` must fail here at `keys:data.attempts[1]`.

## Exact routing

Use the [frozen registry](../fit/cases.json) to select workflows before
reading the candidate. Keep the original reducer for all 225 B-FIT cases.
Require the rejection schema on its 31 cases and this companion on these
four additional cases. The guard rejects any other name at `case.scope`.

| Case | Failed indices | Final index | SHA-256 of original reference.json |
| --- | --- | --- | --- |
| `support-ring4-A` | 0 | 1 | `4c0ed8ba0b2079449e7ebf02545b6c027a200af0ffb5a5264943456a8c37d57d` |
| `support-ring4-phi` | 0 | 1 | `eae5bef75267fbf42740901df4bb5f895eb61c133a9b213c51a9be3a351dc999` |
| `support-ring6-A` | 0, 1 | 2 | `f5b3b9efd066ef1d686b10e88605d880a9ff2adc6c6bac6cbd804a5ce926a7a3` |
| `support-ring6-phi` | 0, 1 | 2 | `98b857a51633ce8a493d38287c762f1d32d78f582efbbb40e5bd82a5d03fdc91` |

The [guard](guard.py) runs the exact SHA-256-checked bytes of the
[reviewed decoder and recursive checker](../fit-export/schema.py).
It verifies the registry and index before looking up the original
`om-fit-4b4a48cd-<lowercase-case>.1` verdict and reference digest. Stage
the exact files below from the review tree. Check the archive externally
before extracting `CASE/reference.json`, including its terminal LF.

| Input | SHA-256 |
| --- | --- |
| fit-export/schema.py | `555017d93d504aaf6abc40d4ff6a13f5eb905eda39f4044a86aac95d86839b61` |
| fit/cases.json | `1bb281816f4807683f65a50d19dde58e42672b25d187c616114d602feb723cb2` |
| records/B-FIT.json | `a74d3767f09f02fd8c8191ef70b738b3c51906d428b9964a604892ab504f7f72` |
| records/B-FIT.tar.xz | `3eeb5293cb310e10be49a66260d9218aabfc977deb0c13cc5d543e0bbf2a4a28` |
| fit/SHA256SUMS in the candidate manifest field | `4b4a48cd01d5ed91272d2bdf36b4d6ba0e5925c0d01897bceeb4fc05737f1400` |

## Byte API and scope

```python
from guard import check
report = check(case, index_bytes, reference_bytes, export_bytes)
```

Supply the exact case-sensitive name and three original byte strings.
Never filter the export, extract a partial object or normalize its JSON
before the check. The wrapper must have exactly `case,manifest,data`,
the registered case, the original fit manifest and `data.verdict=map`.
The decoder rejects duplicate keys at every depth, including escaped
aliases, nonfinite JSON numbers and nonzero bare floats rounded to zero.

Require the full ordered list of attempts. Check typed `rings,radius,ids`
against the reference at every index. Require absence of `reason` on
the final attempt. Select the failed slots by the pinned route even if
a candidate deletes or changes its reasons. Each failed subtree has
**exactly** `rings,radius,ids,reason,M,W_squared` with reason `surplus`.
No additional output, null placeholder, nested cache or diagnostic map
is allowed there. Require the exact matrix dimensions and flat weight
length of the reference. Numeric leaves accept integers, finite decimal
numbers or decimal strings and rational strings with positive denominator.
Booleans, objects, lists and encoded maps cannot stand in for numbers.

| Failed selection (rings, radius/h) | Ordered owner IDs | M for A | M for phi |
| --- | --- | --- | --- |
| ring4 index 0 (2,4) | 0,1,2,4,5,6,7,8,9,10 | 30 × 30 | 10 × 10 |
| ring6 index 0 (2,4) | 0,1,2,6,7,8,9,10 | 24 × 30 | 8 × 10 |
| ring6 index 1 (4,6) | 0,1,2,3,4,6,7,8,9,10 | 30 × 30 | 10 × 10 |

Each weight vector has one entry per row. The terminal trial includes
owners 0 through 11 at (4,6) or (6,8) respectively. The guard returns
`retry-schema-only`, case, verdict, failed indices, final index and the
SHA-256 of both the reference and the full candidate. A mismatch raises
`Rejected`. Unexpected exceptions also fail the job.

Only failed records get the closed recursive schema. The final QR proof,
rank, all numerical M and weight comparisons, K, Kt, W and the transpose
checks remain mandatory in the [independent reducer](../fit-comparison/README.md).
A structural pass alone cannot establish that the final map exists or
is correct. Match both digests to the numerical report for the same
case, with the original input and result bindings. Retain all
[frozen limits](../fit/freeze.json), compiled-path review, provenance,
reverse peer and B-ADJOINT prerequisites. Internal failure states still
require independent review for usable maps that never reach the export.

## Prospective REANA sequence

Use a clean read-only tree with the reviewed sibling files, a clean
import path, original image and CPython 3.11.6. Use one workflow per
job, one CPU and thread, serial native libraries, 4 GiB and 900 seconds.
Run from this directory. Stage the reviewed index as `B-FIT.json`.
Each output directory must be fresh. No submitter is included.

1. Independently review and pin these sources and verify the prerequisite
   reference and rejection-schema evidence. Run a fresh retry preflight.

   ```sh
   python3 -B jobs.py preflight B-FIT.json pilot
   ```

   Review completion and pin `pilot/receipt.json` externally. It records
   the source digests, Python version, checker, manifest, registry and
   index pins, four references and every control ID with its target
   and expected outcome. Dependent jobs require identical regenerated
   receipt bytes and the external digest.

2. Submit all 36 ready control IDs concurrently. Stage the indicated
   case's reference as `reference.json` for each job.

   ```sh
   python3 -B jobs.py control B-FIT.json "$ID" reference.json pilot/receipt.json "$PILOT_SHA256" out
   ```

   The four `pass-CASE` jobs use the complete reference-copy wrapper,
   including its original terminal audit and map. No missing QR proof
   is synthesized. The [32 additional entries](controls.json) specify
   `[case, expected, operation, path, value]`. The two passing variants
   replace the central unit design coefficient by integer 1 or the
   central squared weight by `"1/1"`. The remaining 30 require the exact
   listed rejection. Six separate K insertions cover every failed slot.
   Other controls exercise missing and hidden fields, malformed leaves,
   duplicates, nonfinite numbers, shapes, identities, order, count,
   final routing and byte bindings. The reference-newline control adds
   one LF. The outside-retry control changes only the requested case.

   Each untouched baseline must pass first. Require a changed input for
   each mutation, successful completion, `retry-control-only`, the exact
   matching labels and all matching digests. Retain `baseline.json`,
   `tested.json`, any `wrong-reference.json` and `report.json`.
   A failed baseline, different rejection, exception or missing report
   cannot qualify a control.

3. After successful controls and independent review of the exporter,
   check the four actual exports concurrently when ready. Each invocation
   uses its own original bytes, for example

   ```sh
   python3 -B jobs.py check B-FIT.json support-ring6-A reference.json pilot/receipt.json "$PILOT_SHA256" candidate.json out
   ```

   The command records the action, ID and preflight digest alongside the
   guard result in `out/report.json`. Preserve the exact packet, source,
   image, resources, wrapper, logs, receipts, inputs, outputs, workflow
   status and failures. Require the separate numerical jobs and review
   before any acceptance decision.
