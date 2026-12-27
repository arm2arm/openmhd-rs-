# Independent review of B-FIT rejection exports

27 December 2026 UTC. I inspected `d5fac07ce46e0c065d9b3a32fb1abca836ca3247`
against [the control review](FIT_CONTROLS_REVIEW.md), the frozen reducer
and the archived B-FIT bytes. I ran no project code, tests, builds,
preflight or workflows.

**Proceed with the schema preflight and, once its successful receipt is
independently verified and pinned, the 76 isolated controls.** I found
no malformed control or incorrect input pin. The proposed schema closes
the nested-output gap for the 31 cases ending in rejection. **Keep
candidate comparison on hold.** Six failed attempts inside four
successful cases still need coverage.

## Remaining gap in successful retries

[schema.py:53–67](fit-export/schema.py#L53-L67) deliberately excludes
every case whose registered final outcome is `map` or `admissible`.
The archive contains exactly four successful records with multiple
attempts. Both `support-ring4-A` and `support-ring4-phi` fail for
`surplus` at index 0. Both `support-ring6-A` and `support-ring6-phi`
fail for `surplus` at indices 0 and 1. Their final attempts succeed.

For example, retain an otherwise valid `support-ring6-A` export and add
`data.attempts[1].K` containing a matrix. The registered routing skips
the rejection schema. [owners.py:120–149](fit-comparison/owners.py#L120-L149)
checks the presence of eight named trial fields and compares the recorded
ones. The additional key is never read. The separate final K, Kt and W
can still agree. This is a source counterexample, without execution.

Before comparing candidates, close the failed attempts in successful
exports as well. A separate adapter check can bind the original bytes
to the pinned case and reference, require the same attempt order and
length, and enforce the reference's exact keys, identities, shapes and
numeric leaves on each failed attempt. These six attempts have only
`M,W_squared,ids,radius,reason,rings`. Keep the final map and its QR
proof separate. Exercise the earlier and later failed slots with isolated
mutations. Keep typed failure records free of usable maps internally as
well. The current [support kernel](SUPPORT_KERNEL.md) supplies geometry
and observations only. It cannot establish the later exporter's behavior.

## Scope and input bindings

The change adds only [fit-export](fit-export/README.md), Git tree
`2886d040a0ef35903a5b80e8754eaabe4a9b0dc0`. The original fit tree
`9714fb888344f67f13356e0a903f7977a5a6433f` and comparison tree
`07043963e7585418cf7773138c53e2c4312f40e8` match the reviewed versions.

| Reviewed bytes | SHA-256 |
|---|---|
| fit-export/README.md | `474993226864ecbc8ad321e7ae5b43b5ce89609bead64a0d83304033517a6248` |
| fit-export/controls.json | `17c19628bde814dd98747298ac550fbc44bea0b17293486af6925afedf6470f0` |
| fit-export/jobs.py | `ad0ab8926a435d895dc3a55c94269182e82cc303528853ce3531649cb24a4e2d` |
| fit-export/schema.py | `555017d93d504aaf6abc40d4ff6a13f5eb905eda39f4044a86aac95d86839b61` |
| fit/cases.json | `1bb281816f4807683f65a50d19dde58e42672b25d187c616114d602feb723cb2` |
| fit/SHA256SUMS | `4b4a48cd01d5ed91272d2bdf36b4d6ba0e5925c0d01897bceeb4fc05737f1400` |
| records/B-FIT.json | `a74d3767f09f02fd8c8191ef70b738b3c51906d428b9964a604892ab504f7f72` |
| records/B-FIT.tar.xz | `3eeb5293cb310e10be49a66260d9218aabfc977deb0c13cc5d543e0bbf2a4a28` |
| 31 reference pins | `51e81f55021dfbd097ed05983eeb75f8632ce67ca0c5c53fad6422ab5f7fcae5` |
| 31 input pins | `5e24acbad6938b897a42b1d02b7fc9776e1e8d2e432bdddf10fb5b8c609b57b0` |

The last two digests cover one line per case in ASCII case-name order,
each with the member SHA-256, two spaces, exact case name and LF. The
archived members agree with the corresponding `reference-only` results.
I matched all 31 reference hashes and verdicts to the index. They span
19 distinct reference byte strings. In particular both capacity cases,
the eight opposite-wall cases, the two diameter cases and the four
uncertain decisions share bytes within each group. Preserve the exact
case and original input binding even when digests coincide.

## Structural checks and expected controls

[schema.py:118–175](fit-export/schema.py#L118-L175) checks the wrapper,
fit manifest and selected reference bytes before comparing the data tree.
Duplicate decoded keys fail at every depth. Every object and list follows
the reference, including attempts, empty rows and dependency dictionaries.
Only the designated annotations can be omitted. If supplied, they retain
typed identity. The six zero-space records require one 12×30, one 4×10,
one 10×10 and three 4×12 diagnostic zero matrices. The checker inspects
the original integer, decimal or fraction numerator for exact zeros there
and below R's diagonal. A boolean, extra physical K, embedded object or
string containing JSON cannot substitute for a numeric leaf.

The two completed constraint factors have 3 rows and 2 columns. Each
thin graph has three completed fit factors, 36×30 for A and 12×10 for
phi. The attempt's M supplies the row count through the nested audit.
The [proof inventory](fit-comparison/enclosures.py#L102-L195) therefore
requires 26, 2,567 and 317 endpoint pairs per respective factor, covering
unit columns, sizes, reflector cuts, upper R, full inverse, both norms
and Z only for completion. Thin graphs retain outer resolution rejection,
attempt reason `condition` and both nested `rank-ratio` verdicts. Zero
scale has only the factor verdict. Decision injections have only the
outer verdict. The fixture's unit placeholder pairs establish structure
only. Numerical enclosure and agreement still require the frozen reducer.

| Group | Copy passes | Other passes | Named rejections |
|---|---:|---:|---:|
| Geometry and support | 18 | 0 | 24 |
| Empty spaces | 6 | 2 | 10 |
| QR and decisions | 7 | 1 | 8 |
| Total | 31 | 3 | 42 |

I traced the [45 additional entries](fit-export/controls.json) against
the archived paths and fixture proof keys. The three positive changes
omit optional zero-space annotations, use `-0/7`, or omit the constraint
control's null basis. The five raw replacements have unique targets in
their respective wrappers. Three duplicate keys include an escaped
alias, and NaN and `1e-900` route to `json.range`. The reference rebind
changes only the final byte sequence by appending LF. The baseline must
pass first. [jobs.py:90–110](fit-export/jobs.py#L90-L110) permits only
the registered label from the tested check, with unchanged candidates
allowed for copies and the changed-reference control. Unexpected errors,
missing reports and wrong rejection paths fail.

## Execution and evidence boundary

Use the reviewed read-only files, a clean import path, the original
image and CPython 3.11.6. Preflight records the four source hashes and
Python version. Their independent verification belongs to the workflow
review. It also checks the registry and index, without opening individual
reference members. Verify the archive externally and stage each exact
member including LF. Pin the preflight receipt bytes and SHA-256 before
submitting all ready controls concurrently, one REANA workflow per
case-sensitive ID, one CPU and thread, 4 GiB and 900 s each. Retain the
packet, commands, image, resources, completion status, inputs, receipts,
baseline and tested bytes, changed reference where applicable and reports.
Check the ID, action, digests and both labels against the pinned inventory.

Keep `schema-control-only` separate from `rejection-schema-only`. Match
the latter's candidate digest to the **same unmodified bytes** in the
numerical report. The schema cannot identify a map hidden in internal
state or establish the meaning of permitted numeric arrays. Preserve
compiled-path and epoch review, all 225 original input/result bindings,
numerical gates, reverse peers and the separate B-ADJOINT prerequisites.
