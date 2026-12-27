# Independent review of the O7a reference results

27 December 2026 UTC · Codex worker · static review of
`b55faf67488c02ac029de26f1bb21d250e4c0800`. Paths below refer to that tree.

**Decision — source work may start** on a serial, fixed-geometry,
non-evolving auxiliary velocity candidate and its measurement interfaces.
The 137 kernel and 33 grid **reference** cases are accounted for. The
recovered chart case counts once. I found no reference discrepancy that
blocks this slice. Candidate comparison and acceptance remain open. No
bounded step, coupled gauge, moving mesh, galaxy run or default change is
authorized by this review.

## Basis and custody

I used Git blobs, archive listings and streams, JSON fields and SHA-256
checksums. I did not execute project code, replay a reducer, regenerate
numerical results, build, submit jobs or inspect a live service.
The original `docs/galaxy/BOUNDARY_MHD_SPEC.md` §§9, 11 and 12 and
`BOUNDARY_MHD_KERNEL_REVIEW.md` govern the decision. All eight registered
source hashes match `48d2cd14947e437cdcbb8f5066093c63f623e497` and those
files are unchanged in the reviewed tree. M1 acceptance supplies its
scoped periodic fixed/rigid 2.5D prerequisite only.

Under `benchmarks/galaxy/bounded-mhd/`, I checked the ten members of
`auxiliary/SHA256SUMS`, the 170 LF-inclusive case hashes against the plan
and the 55 word-row hashes against the cases. The literal decision covers
`5f6be12a15d999edd70b9946a63d06adaee91a5a`. It followed the correction
of the word-level denominator lookup in `10b6bd28`. The scale is the
shared nodal D. The frozen payload is unchanged since the correction.

| Object | SHA-256 |
| --- | --- |
| `auxiliary/SHA256SUMS` | `6e7187668233fd867746b77c903a5eb3245a0250e50dc99b65e09fab2b16a754` |
| `auxiliary/v1/registration.json` | `0b8db64445aaeb9f1a5ccb68dee4763ac5a775d9023ce8c89c8d322b42d2ba4b` |
| `records/kernel.tar.xz` | `1af56db786115c2d3db31fc894ada04137c9b1dc385c692673192ee493861389` |
| `records/grid-pending.tar.xz` | `f1b191ce0711266314b275d9428b50694b6124ea07cbcdd933f10c143a82d632` |
| `records/grid.tar.xz` | `39d1f8870adfd492eeb06d2e9ec8143f9b7189e0fccae2ff88c8606b7b319276` |

Both complete archives carry the same import and reducer prerequisites.
The latter accepted `center-000` and rejected the widened weight and
self-partner. The 137 provenance records bind the packet, environment,
literal decision and both prerequisites. The 33 additionally bind
`auxiliary/kernel-review.json`, whose authorization was limited to the
grid references and whose reference digest matches the kernel archive.
I matched every final case ID, phase, case hash, registration hash and
outcome to the frozen inputs and both member hashes (reference and receipt)
to its workflow index. All rows say `exact reference only`. Receipts
record Python 3.11.6, x86_64, 2 GiB and completion. The CPU cgroup line
`max 100000` does not prove a one-CPU quota.

## The missing chart case

The 10:13 UTC snapshot from `c9435bbb` still has 32 cases, including 11
cache rejections. Its index equals the final case map with just the rescue
entry removed. The 102 common archive members, including the prerequisites,
have identical listings and ordered payload streams (concatenated SHA-256
`27b84cfd6134480b0740db23dc4ec3305b858751b9b090ae4bb259fd87e1e79b`).
The three additions are the chart reference, provenance and receipt.

I cross-checked `recovery["stale-chart-sha256"]` in
`benchmarks/galaxy/stellar-winds/magnetic/layered/scheduling.json`.
The original `om-aux-6e718766-stale-chart-sha256.1`, created at 09:35:15,
was pending at 12:17:54 and 12:18:02 UTC with no start, steps or end.
The stop was declined. Its later fate is unknown. The recorded input
digests match those on `om-aux-rescue-6e718766-stale-chart-sha256.1`,
which started at 12:18:17 and finished at 12:18:24 UTC.

| Binding | SHA-256 |
| --- | --- |
| `packet.txz` | `2fa946ab8143f059b36ec6a77297e4d84c4fce1dfa8243f261185b359c34da79` |
| `reana.yaml` | `0dd13f13a5c75bc68e31533d4cb0e67b8e40c58c0f2d5b3271477524e3280a1c` |
| Registered case row | `b706556ddc25f51514037e43b24b8e7efd781f81ee8c10c4839d0fef7efb1562` |
| Recovered reference | `aa2db1e21343a6e377823ff703cea1e9f32107716a2b1767a7726ea25765d2d9` |
| Recovered receipt | `94a61830107e2f6483690f0f1e7acb2e286dcf0aeeeb33b4ea25017745ee9c38` |

The receipt digest joins the scheduling record to the final index and
archive. The receipt names the reference digest. Only `chart_sha256`
changes from `989fc6f3…` to the registered `da60dd14…`, yielding
`reject-cache`. The original contributes no observation. Keep any later
result separate. `records.py` checks matching input bytes at collection
and routes this one ID to the rescue. Offline archive verification alone
cannot reconstruct the submitted files or the scheduler history. I relied
on the recorded input bindings for those claims.

## What the references establish

* **137 kernel cases.** The 118 values comprise 39 spline probes, 52
  depositions and 27 jet fixtures. The exact truncated-power oracle checks
  the even cubic and its first two derivatives at five knots and on both
  sides at 2⁻⁸, 2⁻²⁰ and 2⁻⁴⁰. The four additional values at ±1/2 and
  ±3/4 are 23/48 and 121/384. The old signed cubic is distinguishable.
  The other 19 outcomes are 13 mutant witnesses, two ambiguous image
  boundaries, three unresolved root supports (empty, underflow, uncertain
  D) and one forbidden real plane owner.
* **Images and parity.** Owner 41 and the nonzero anchor enter as separately
  rounded dyadics. The independent scan over shifts −4 through 4 covers
  strict support since omitted shifts satisfy |r| ≥ n(2|m|−2). The 55
  ordered key lists including the grid controls match the literals.
  Wall partner indices are reciprocal, with equal recorded weights and
  opposite normal velocities. The raw wall N entries vanish at positive
  unsigned D. Each root endpoint retains 64 words for the interior owner.
  Coincident plane and corner controls retain multiplicity. `center-000`
  gives D = 1 and S = (1,2,3). Each jet fixture has 24 entries and zero
  odd-wall values. The gradient mutants distinguish a surviving normal
  derivative of 8 from a required tangential-component derivative of zero.
* **15 grid values.** The 12 Hermite samples give identical left and right
  values and all nine Jacobian entries on each middle plane, and zero
  normal velocity at the six walls. The relative payloads of `reorder`,
  `boost-a`, `boost-b` and `unequal-012` agree exactly after removing the
  two laboratory fields. Boosts operate on prescribed relative inputs.
  A live laboratory-to-chart conversion and bitwise candidate reductions
  still need testing.
* **18 grid decisions.** Odd-lattice coverage gives 125, 729 and 4913
  nodes at requested 4, 8 and 16 with minimum D = 1/27 by separability.
  The three fallback records share all node denominators, word hashes and
  cache data through 4 empty → 2 underflow → 1 positive (125, 27, 8 nodes).
  Algebra rebuilds, restart reproduces the reference, physical policy
  rejects coarsening. Each stale key differs from the same valid cache
  by one field among kernel, QR, stage, geometry/state/source epochs,
  active grid, anchor, time and the source, owner-map and chart hashes.
  These 12 witnesses test key inequality. The oracle never loads a
  candidate checkpoint or attempts a cache reuse or state commit.

## Required before candidate results can count

1. Preserve `anchored-even-beta3-v1`, `boundary-qr-frobenius-v1` and the
   registered chart, image, root and jet policies. Record outward bounds,
   support decisions including exclusions, raw sums before zeroing, sorted
   words and shared centred xyz jets. Keep the 10⁻¹² kernel/parity, relative
   D, raw normal N scaled by unsigned S, jet and Hermite/C1 limits and
   the registered 10⁻¹⁰ other algebra scales. Reject ambiguity, never
   floor D, substitute u = W or promote a coarsened physical grid.
2. Close the candidate comparison gaps independently. In `auxiliary/compare.py`
   lines 138–142 the Hermite check only bounds error. At `hermite-x-lower`
   an outward triple [0, 2⁻⁴¹, 2⁻⁴¹] for the normal velocity encloses the
   exact zero and fits 10⁻¹², yet its point violates the exact wall zero.
   Require rejection as a control. Lines 143–146 check only the rejection
   payload. A top-level `grid` beside valid `stale-chart-sha256` rejection
   data would go unchecked. Reject it, duplicate keys and other unknown
   fields. Bind the archived reference bytes and check every reflected
   pair and shared trace, bitwise order invariance and both boosts.
3. The reducer explicitly leaves whole-grid and mutant checks separate.
   Require candidate evidence for every node and rebuilt jet, the full
   fallback branch and a genuine checkpoint round trip. Exercise cache
   identity and non-commit on mismatches across old, predicted, final and
   discarded states. The oracle's JSON round trip and altered key pairs
   cannot establish those properties.
4. Independently review and freeze candidate source, exports, reducer
   controls and provenance before measurement. Require fresh REANA build
   and preflight dependencies, then one workflow per independent case,
   ready cases concurrently, one thread, 2 GiB and 300 s per algebra case.
   Keep the physical, moving-stage, restart and full boost gates separate.
