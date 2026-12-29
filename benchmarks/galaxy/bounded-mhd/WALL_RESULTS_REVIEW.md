# Independent review of the prescribed B-WALL results

27 December 2026 UTC. I inspected Git objects through
`1448d2e5aefe6da14f8080f37757255aeddea2dc` and its parent
`9e1b407a5c29aaf5bb68a5368944f01ee943b350`. I read source and decoded
archived records, compared bytes and hashes, and checked the reported
limits. I ran no project code, solver, numerical test or workflow.

**Proceed with prescribed wall states in a serial, fixed-geometry,
non-evolving bounded coupling test.** I found no blocking discrepancy in
the 263 measurements or six follow-ups. This covers the registered
[W1–W5](../../../docs/galaxy/WALL_RIEMANN_SPEC.md) single-face incidents
at ρ₀ = p₀ = μ₀ = 1, γ = 5/3, Bn = 0, unit area, time zero and weighted
duration 1/32. The 180 positive proposals may supply exchanges. The other
83 cases must stop the proposal without an exchange.

## What ran and what the archive binds

The mhd-core source, adapter, policy, field map, reducer and references
are unchanged since the [reviewed export](WALL_EXPORT_REVIEW.md) at
`cd6c23e3feea3e74e2a7bc520119e09f8c60064a`. Incident
and oracle source bytes match `c54ead60`. I matched all 252 ordered
incidents and reference branches, the fixed request fields and each of
the eleven single-path mutations to the [policy](wall/POLICY.md).

| SHA-256 binding | Digest |
| --- | --- |
| Measurement executable in receipts | `9cd5091034d77ea4f30dedb8a55e8a566211a154ccd6bff59cb7de2a3a2597dd` |
| Requests | `b5b6fd9dfd1b8509e9a18f0569b54a0dbd31d388be319db2e574c3690f3e993d` |
| Complete export archive | `4aea5ccebde65f0f6c5466e49f1c7dad5d3fa48cf31295c980ab29caa03eaf35` |
| Ordered candidates | `c032405ec363858c4e8c7b277f3a51bdc9ba8a38cdc55ca28532852cf1b67391` |
| Independent references | `96c43c45438a8eaa8eeb258f81cb674043cd0463653df927520d5cb7e7587bf5` |
| Comparison archive | `75692323ed4863465ab47fd622962f07835a1a9f7f8731749a6b491eeb10c31b` |

I matched all 794 files to the [index](wall/exports.json), with one
preflight and 263 distinct selected workflow IDs. Preflight ended at
10:01:00 UTC before the first measurement at 10:01:28. All 264 retained
measurement receipts, including the superseded attempt, bind the same
binary, adapter and pilot, the actual script and packet row, the output
archive and each of its ten files. The scripts also pin the canonical
request body separately. All stderr files are empty. In request order
the 263 selected candidate files reproduce the committed stream exactly.

* **ten-xp-2.** The [collection notes](wall/README.md) report a database
  failure despite a complete receipt. Both receipts bind the same script
  and request. The compressed outputs differ, but every unpacked file is
  byte-identical. Only `om-wall-retry-cd6c23e-ten-xp-2.1` contributes.
* **minus-xp-0.** All 791 files and corresponding index entries in the
  [pending archive](wall/exports-pending.json) are unchanged. The rescue
  `om-wall-rescue-cd6c23e-minus-xp-0.1` adds exactly the missing script,
  receipt and output. Its packet digest
  matches the `f35f87cc…0284ce` pin in [exports.py](wall/exports.py).
  Its receipt ends at 12:18:22 UTC, before comparison preflight.

Collection checks the original submission files for retry equality,
including the stalled case's workflow definition. Git retains packet
digests and the measured inputs, but lacks the submitted packet archives,
workflow specifications, executable and live status records. I cannot
independently recheck those collection-time facts, the build-to-binary
mapping or the final fate of the original pending submission. The evidence
establishes one selected result per case. The receipts show 2 GiB.
The scripts set one thread. CPU cgroup `max 100000` establishes
no hard one-CPU cap.

## Actual bytes and dispositions

I checked every 41-token wire against its owner views, binary64 words
and limits. Every raw field and saved mirror vector agrees with the
corresponding serialized observation. Both 276-byte state images match
the request, including the two owner records, gas, frozen cold and metal
fractions, wall and quadrature data. Both journals start with zero counts.

* **18 contacts, 90 fans, 72 shocks.** All stars have positive density,
  thermal pressure and traction. Each root interval contains its reported
  point. The pressure intervals contain both reported and reference
  traction. All 162 probe intervals contain the reference vacuum speed.
  The 128-byte success journals each contain one gas and one support entry
  matching the printed impulse, torque and work with opposite sign bits.
  Both fluxes have zero mass, cold, metal and induction components. The
  relative normal EMF is nonzero in 162 solutions.
* **83 refusals.** I matched all four digests per refusal to the actual
  files and compared the images directly. State and both empty journals
  (16 bytes together) are unchanged. All reason/stage pairs agree, with
  36 vacuum encounters and 36 unresolved thresholds. The signed edge
  distances match all policy entries, including three positive gas and
  six positive mixed edges. Even these nine reject. The other eleven
  cover four identity, two profile, three incident, one bracket and one
  bisection failure. None returns a solution. The two forced solver errors
  have distinct stages and zero iterations.
* **252 B10 mirrors.** Both raw tractions are negative in precisely the
  144 flagged fallbacks. Those HLLD states and tractions match HLL.
  All three signed thermal pressure series have no negative entries.
  For `recede-xp-0`, raw traction is −0.275398 and physical Π is
  +0.249184. The mirror never supplies wall pressure.

## Six follow-ups

I matched the preflight and all six `om-wallcmp-9e1b407a-*` scripts,
receipts, compressed reports and each inner file, including all eleven
input hashes against the parent. Every follow-up starts after preflight
ended at 12:19:49 UTC and binds its receipt as pilot
`60f7e92375a9c8997b18c0e3cd0c796d1b0ff71ee1fa6efd0f3122de536fd713`.
All wrappers report status zero and completion. I checked the full
reducer hashes, case inventories and actual changed records as well as
the [archived summaries](wall/comparison.json.xz).

| Workflow | Recorded result |
| --- | --- |
| `snapshots` | 180 solutions, 83 rollbacks, 252 mirrors, 144 fallbacks. The archived check also recovered signed pressures from the eight-component vectors. |
| `complete` | Reducer exit 0, 263 cases, no failures, 150 rotation pairs and 120 boost pairs. |
| `small` | Only `rest-xp-0` CFL changed to 0.125. Exit 1, `contact.fast_speed`. |
| `reversed` | Only `rest-zm-2` waves changed to [10⁻¹³, −10⁻¹³]. Exit 1, reversed pair at decode, leaving 179 solutions, 149 rotations and 119 boosts. |
| `nonzero` | Same case with ordered [−10⁻¹³, 10⁻¹³]. Exit 1, `contact.zero_waves`. |
| `low-fan` | Only `gas-xp-0` leading wave and corresponding CFL changed. Exit 1, `state.cfl`. |

For the complete report I checked branch-specific metric coverage and
pair membership, all 96 recorded maxima and all 13,608 limited entries.
The 1,422 raw or probe-width diagnostics carry no limit. The largest
scaled pressure width was 9.004898 × 10⁻¹³ (`ten-xm-0`), and the largest
boost error was 8.754089 × 10⁻¹³ (support lab work, `double-xm-1`), both
against 10⁻¹². Among the state and jump checks, the largest error was
4.239520 × 10⁻¹³ for the energy jump at `plus-zm-2` against 10⁻¹⁰.
These archived comparisons establish no margin for other inputs.

## Conditions on the next test

1. Freeze and review the new inputs, expected exchanges and failure
   witnesses. Require matching build preflight and separate REANA cases.
   Bind the incident digest, real CellId, full FaceKey, signed patch,
   geometry/state/time epochs, face point, area, W, origin and quadrature.
   Exercise stale identity, duplicate application and a failure after
   earlier proposals. Compare the full committed state and nonempty ledgers
   before and after rejection. This fixture only appends after success.
2. Use one real incidence. In the trial budget subtract the outward lab
   ALE exchange once, with momentum Πn and energy Π W·n. Preserve the
   normal A source and opposite support entries. Check patch and total
   budgets, keeping
   face torque separate from centroid representation torque. Retain
   branch, uncertainty and CFL. New incident scales or quadrature need
   their own reference checks.
3. Keep prescribed data explicit. For reconstructed data independently
   qualify B-FIT at the actual wall, record and gate raw Bn before
   imposing exact zero, and retain the incident relative normal velocity.
   The [bounded contract](../../../docs/galaxy/BOUNDARY_MHD_SPEC.md)
   still requires operator/adjoint, consistency, gauge, cleaning and
   auxiliary evidence, moving geometry and GCL, full stage transactions,
   restart, boost and field tests. No evolved cell, fitted magnetic trace,
   moving mesh, gravity/source coupling, isolation or disc run is qualified.
