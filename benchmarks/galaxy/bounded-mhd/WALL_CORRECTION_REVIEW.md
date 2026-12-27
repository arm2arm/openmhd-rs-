# Independent review of the B-WALL signal correction and scalar archive

27 December 2026 UTC. Separate Codex source and receipt review. Paths
below are relative to `benchmarks/galaxy/bounded-mhd/wall/` at the
identified commits. I invoked no packet code, test, build, solver or
cluster service.

## Decision

**Both findings in [the earlier review](WALL_POLICY_REVIEW.md) are
resolved in source.** I support freezing the corrected comparison for
the stationary, serial, fixed-geometry single-face problem. **The
pressure and conservative exchange implementation can start once the
matching reducer preflight and all six controls below have succeeded
and their receipts have been checked.** The scalar archive is suitable
for that comparison. I found no reason to repeat the 252 scalar solves
or to change a physical tolerance.

The scalar preflight and the revised reducer preflight are separate.
At inspection the local status snapshot for the latter said `queued`.
I saw its staged payload but no completed reducer-control receipts.
This review makes no execution claim for those jobs or any candidate.

The [M1 decision](../../../tests/reference/m1_final_acceptance/acceptance.json)
is accepted in its stated periodic fixed/rigid 2.5D scope. The
[boundary contract](../../../docs/galaxy/BOUNDARY_MHD_SPEC.md)
§§11–12 requires independent review and registration of B-WALL,
B-FIT and B-ADJOINT before this slice. The corrected tree includes the
wall literals and policy, the exact reviewed fit tree
`9714fb888344f67f13356e0a903f7977a5a6433f` and the
[separate operator review](FIT_REVIEW.md). The latter holds both map
comparators and conditions the adjoint references on the fit results.
Those holds still apply. The isolated pressure routine takes a prescribed
incident state and has no numerical dependency on a fitted mesh. Using
it on reconstructed states requires the raw incident Bn trace gate and
the corresponding operator evidence.

## Source boundary

| Subject | Immutable identity |
| --- | --- |
| Prior review | `e579b120e519d906925c040122035a62200e4adb` |
| Scalar archive | `c1d697fcdbd8e29241eea55592224b63e6021267` |
| Correction | `6916bf12b61fc3e927d682199c9dec8014e4959a` |
| Corrected wall tree | `341471657cc663e8531ab83b6b53faaf00f06532` |

The earlier review is byte-identical in the corrected tree. Only
`POLICY.md`, `reduce.py` and the new `check_signals.py` differ from
the archived wall tree. The literal, oracle and input notes match
`c54ead60`, and the runner matches `f0910f6b`. The W1–W5 and bounded
specifications, kernel review and interior solver are unchanged from
`48d2cd14`. The policy and field-schema SHA-256 pins in `reduce.py`
match their blobs.

| File | SHA-256 |
| --- | --- |
| POLICY.md | `f1370e6c2a5f66649ff951fdd6211d098aa0e76a046fbf3ae08d4f24d7536eb2` |
| reduce.py | `98184299c0565aa09806f30ad1a0f8115538391c6a57da26dc5b6c6b4fc8e4c7` |
| check_signals.py | `6c4c3c3540077bd10e4eabff1ad5ba8690c0357852ed48bdd12485ab9ae9fc1b` |
| collect.py | `3d70a471a2b9362e6368cc81e5b21a79c634649192bc9452a04ab8dbebe35c90` |
| references.jsonl | `96c43c45438a8eaa8eeb258f81cb674043cd0463653df927520d5cb7e7587bf5` |
| receipts.jsonl | `35dfcca16d67865a4ddc3fe88e78a7457618f58bb18dd0db98f37bbf98a9ad68` |

## Corrected speed checks

1. **CFL bound.** `reduce.py:179–194,426–442,459–476` reconstructs
   the velocity difference and field from the literal binary64 inputs.
   At contact it requires exactly the upward binary64 rounding of
   `sqrt(5/3 + |Bt0|²)`. This excludes the prior 0.125 example. Conversion
   to nearest followed by one step toward positive infinity only when
   the exact converted value lies below the independent Decimal value
   implements the specified ceiling. Nonfinite results fail. For a fan
   the comparison uses both `a−cf0` and `−sqrt(γp★/ρ★ + bρ★)`. For a
   shock it uses `−a/(ρ★−1)` twice, with the archived density in these
   unit-density fixtures. All branches require positive CFL and coverage
   of both the reported and independent maximum magnitudes. The 1e-10
   wave accuracy tolerance cannot discount this lower bound. This is a
   ceiling of the independent high-precision estimate. The implementation
   must still show conservative arithmetic for its own returned bounds.
2. **Wave order.** `decode` at lines 90–104 orders every pair after
   binary64 conversion and rejects nonzero underflow. The contact check
   requires two numerical zeros, allowing either sign. An ordered small
   nonzero pair now fails even within the state tolerance. Strict negative
   fan order and the equal negative shock pair remain enforced. The
   complete reduction decodes the row and calls `check_state` on every
   positive solution, which calls `check_signals` before the root check.

## Required reducer evidence

The staged preflight package had SHA-256
`6149814c49c2b48213116727eed0fa165bf803b920a32de6c86e37b164ed9f33`.
Its seven source and data members matched the corrected tree, including
the scalar archive. The wrapper imports the modules, checks 263 requests
and the archive pin. Preserve its successful receipt and verify the
same seven members for each subsequent wrapper. Use one REANA workflow
per independent control, concurrently when ready, one CPU, one native
and Rayon thread, 2 GiB and 300 seconds each.

| `check_signals.py` argument | Required observation from the inspected code |
| --- | --- |
| `archive` | All 252 rows pass the separate 400-digit W2/W4 consistency and signed-distance checks. Retain the printed maxima. |
| `valid` | The rest contact passes. The squared predecessor and chosen bound straddle the actual literal fast-speed square. |
| `small` | Only `contact.fast_speed` fails for 0.125. |
| `reversed` | Decoding rejects the reversed pair with `waves: reversed pair`. |
| `nonzero` | Only `contact.zero_waves` fails for the ascending nonzero pair. |
| `low-fan` | Only `state.cfl` fails. The gas head moves toward zero by about 1e-13 and the reported bound covers that head while falling short of the independent head. |

The gas case has b=0, so the control's tail formula needs no magnetic
term. These are targeted decoder and helper checks using sealed inputs.
They do not feed a damaged 263-row candidate archive through the CLI.
Retain end-to-end negative archive checks when candidate output exists,
including the four mutations from the earlier review. A helper result
alone cannot detect a future bypass in the full reduction.

## Scalar archive and original receipts

I inspected the local downloads read-only, independently of
`collect.py`. For preflight plus 252 cases, all **253 receipt and 253
progress SHA-256 values** match the corresponding entries in
`receipts.jsonl`. Each intent and single terminal status names the
expected workflow, run 1, finished. Every receipt contains the correct
package hash, case and status zero. The successful preflight ended at
09:01:22 UTC before the first case was created at 09:03:42 UTC. The
earlier failed preflight with package prefix `3ae03794` is separate.
All 253 successful packages hash to
`c0c7e921eebd1f78800d884e496365e6e6d7b08d44d051f8d9fb8cd33024d143`.

The packed input notes, incidents, serializer, independent oracle and
runner match the Git blobs. The outer `run.sh` has SHA-256
`8d971a3df6d20a44191d45647d8d9038181d1373c1c63f41ab3569ccc58432e3`.
It records the return status and propagates it. The saved workflows
pin the documented image digest, package and individual case command
and declare one CPU and 2 GiB. The runner caps threads, wraps the
oracle in 285 seconds inside the 300-second timeout, and verifies four
inputs. Every progress header has the four OK lines, Python 3.11.6
and 2 GiB. The recorded CPU cgroup reads `max 100000`, so the workflow
request is verified but a hard CPU quota cannot be inferred. The
preflight progress ends in `PREFLIGHT OK`.

Concatenating the 252 final progress lines **with their original line
endings** in incident order gives exactly the reference SHA-256 above.
All case names and branches match in order. There are 18 contacts, 90
fans, 72 shocks, 36 thresholds and 36 gaps. Only the 180 regular rows
carry traction. The archived edge signs match the independent table in
boost order, with three positive gas and six positive mixed distances.
All other 27 edges and all 36 gaps have negative distances. All 36
edges still require unresolved rejection. The printed signs are receipt
evidence. The independent physical check is the `archive` control.

`collect.py:28–42,79–103` checks original status and receipt content
only in download mode. Archive-only replay checks pinned files, row
order, digest shape, domains and signs. Without the downloads it cannot
establish which workflow ran. Similarly, `reduce.py:608–660` takes the
reference digest and candidate binary digest from the caller. Supply
the independently sealed archive hash above and the actual candidate
build preflight hash. Rehashing an arbitrary input at invocation would
defeat that binding.

## Implementation boundary

Keep the [pressure contract](../../../docs/galaxy/WALL_RIEMANN_SPEC.md)
and B10–B12 separate from the interior mirror diagnostics. Preserve the
strong-shock x bracket through pressure evaluation, directed uncertainty
and typed rejection with unchanged committed bytes. Require zero mass,
cold, metal and induction exchange, outward stress Πn, one laboratory
energy transform, the physical normal EMF and opposite signed support
ledgers. The 1e-13 reference, 1e-10 state/jump and 1e-12 root, exchange
and symmetry limits stand.

After implementation, independent source review, matching build preflight,
263 separate candidate observations and a complete reduction remain.
Verify the actual request and binary bytes, raw fallback states and all
83 rollback snapshots independently. Keep the 150 rotation and 120 boost
pairs. No result here qualifies cell updates, moving walls beyond joint
translation, bounded MHD, or a magnetized disc run.
