# Independent review of the serial B-FIT proof chain

27 December 2026 UTC. Source and existing archive inspection only. I ran
no project code, tests, builds, preflight or workflows.

**Proceed with the nine isolated controls after matching immutable
preflight.** I found no severe defect or control hold in
`14f3af0fe573e4d3795a9fb03e498ce113655c91`. The four baseline paths
include a required rejection for the thin fit. The five mutations must
fail for their exact registered reasons. This decision covers one QR
attempt per synthetic design. Full export and comparison remain open.

## What must be staged together

The change adds only `fit-chain/` on
`a33e64032efcc0b719ff3f2a1541a5723b281f15`. The `fit-chain/` tree is
`9e208be799a87de36c2c8cc0a9463a9c98dade1c`. The `fit`, `fit-comparison`
and `fit-proof` trees agree with
`7a90b82528ce3ad5f5520c3445de34876bdca158`. Take the Rust archive from
that latter revision. The chain commit alone lacks the archive and
Rust writer. The sibling packager must be the original reviewed file.
My separate implementation at `b4a67346a` is outside this review and
would fail the loader's digest check.

| Input | SHA-256 |
|---|---|
| `fit-chain/chain.py` | `310daf4707277c6560c5c1841b6c200d886d27989282bcecd2b2debc89942650` |
| `fit-chain/inputs.py` | `8b36b0299d8ad5d5938e9aa2518bed322fd0fa63f9c44d0ddf250aa176b9a121` |
| `fit-chain/graphs.json` | `ed36f289e8da746c5732ecee26c43aa33a9838d0063c0fa6247f00669bd35a9f` |
| `fit-chain/controls.py` | `3bb4390e6deff3bc12f6d1ffa1eafb32de62eebab153148ffaf5d9fc8f1e288d` |
| `fit-chain/controls.json` | `cfb1fe5bfb3de319d7bcb8a21de5cf36730e20e8836aa4b61789d918e961c8f2` |
| `fit-proof/qr_proof.py` | `af6e5db535432f6dbb489872714806676cb1dd0a8db5704370837ff341e69307` |
| `records/serial/witness.json.xz` | `7b7db8824444c1a1f0cd878db622c5d4e0395c470017c2ddc99d3dd6109bcea5` |
| `records/serial/proof.json.xz` (prior evidence) | `5f5ae4f1287a5f187dc2df84df6ae6a53947f8059b148bc12d1e89ab6595185c` |

The bounded Rust directory is identical at `8c363280`, the archived
build `36ec3c93` and `7a90b8252`. All 13 named logs record one pass,
zero failures and successful receipts with the same build pilot and
executable `577bce08fb7866ebe60d68f5a270f99c2a48c4764e7dd32958f2b95bcac66169`.
All 11 emitted file hashes match the receipts. The six weighted files
match `controls.py:22–29` byte for byte including LF. Both the archive
and raw-directory routes check those fixed pins. The other five files
match the Python 3.11.6 preflight. I checked the 42 returned tarball
digests and reports, including eight passes and 34 named rejections.
They use the same original module and pilot. Each cohort follows its
preflight. These earlier jobs supply the inputs and single-factor evidence.

## Geometry, identities and proof propagation

* `inputs.py:27–38,69–101` matches `bounded.rs:183–213` and the Rust
  `qr/witness/tests/graphs.rs` fixtures. All synthetic IDs share a high
  word, so sorting their low integer indices gives CellId order. The
  corner has h = 1/2, offsets −1/2 and mask 4x + 2y + z. Two rings
  select 0 through 6. The vector repeats that order for x, y, then z.
  The persistent unit8 lower corner instead has ID suffix 4 and its
  stored observation order differs. The synthetic files cannot stand
  in for those mesh witnesses.
* The interior graph gives 8, 10 and 12 samples under the three inclusive
  cuts. Both early attempts lack the required 12. Owner 11 lies exactly
  on the sixth ring and radius 8. Owner 12 misses the radius and 13
  misses the ring. The thin star includes all twelve at the first attempt.
* The two power orders, tangential grouping, derivative before factorial
  and exact entries agree with `trace.rs` and `design.rs` after division
  by the common P3 divisor. The rational elimination keeps the first
  independent raw rows. The frozen lower-plane dependencies and archived
  IDs agree on scalar rows 0–15 and 20–22, and vector rows 0–17, 19, 21–23,
  27, 30, 32, 36 and 37. The resulting dimensions are one and three.
  `Design.check` also requires the retained prefix to be independent and
  the stacked matrix to have full column rank.
* `chain.py:113–152` agrees with `fit-comparison/enclosures.py:198–221`
  and `qr/weighted.rs:30–69`. Empty L supplies I. An unsuccessful
  constraint forbids a reduced witness. Each admitted Z column uses the
  checked score and both submitted decimal endpoints, with no display
  hull. Each exact s = W² gives √(1/√(1/s)) times the ordered MZ dot
  product. The reciprocal 1/s is exact before binary64 conversion.
  Completion IDs ascend from zero. The archived constraint/reduced cut
  counts are 1029/15 and 2117/92. Both unconstrained fits have 317 cuts.

## Why the registered mutations discriminate

The runner checks and saves the unmodified baseline before the mutation.
Only a matching `chain.Rejected` from the changed trial counts. The two
Z probes modify a deep copy after authentication and call the same
`_finish` as the ordinary path. They do not alter any producer bytes.

| ID | First required failure and reason |
|---|---|
| `z-width` | `reduced.positive:size.0`. All 20 scalar intervals contain [−2,2] and retain the original scores. Every row has a constant term, every weighted dot interval spans zero, and the scale still overlaps the original cut. Its lower endpoint becomes zero before division. |
| `z-score` | `reduced.score:size.0`. The first vector completion column loses every score while retaining its proof. The recomputed size score is zero. The wire has `3ffb13742a41cf55`. The bit check precedes positivity. |
| `wall-order` | `constraints.score:size.0`. Swapping the first two retained vector rows preserves rank and IDs but replaces squared norm 81/64 by 5/4. |
| `owner-order` | `reduced.score:unit.1.1`. The ±x pair has equal weights and identical constant entries. Both first norms survive. The archived normalized x scores at slots 1 and 2 differ only in sign. |
| `thin-rounded-weight` | `reduced.disjoint:size.0`. At owner 5, t = 1/s = 1 + 2⁻⁵⁴ rounds to one, so replacing s by one preserves the score. The constant-column squared norm increases by 1 − 1/√t. The norm shift exceeds 2⁻⁵⁹, far beyond the archived eight grid units of 2⁻²⁸⁸ and the 120-digit decimal padding. |

For the thin mutation, the difference of the two squared norms equals
2⁻⁵⁴ / (√t (√t + 1)). The denominator is below 3 and the two norms sum
to less than 8 because each contains twelve weights at most one. This
gives the stated separation even though the score is unchanged.

The thin shear z = x + 2⁻²⁷ z_old preserves exact rank ten. The archived
pivots are 0,2,1,7,6,5,3,9,4,8. Require a positive final R lower bound,
0 < ρ low ≤ ρ high < 10⁻¹⁰ and κ low > 10⁸, with `rank-ratio` taking
priority over condition. Ambiguity fails this control. This records a
completed rejection on one support, without resolving later attempts.

## Collection and limits

Pin the clean source layout, image, Python runtime, nine IDs, archive
and preflight receipt externally. The runner reports source hashes after
the trial. Run ready IDs concurrently on REANA, one workflow each with
one CPU, one thread, 4 GiB and 900 seconds. Require exit zero,
`chain-control-only`, exact labels and file hashes. Retain the original
bytes, inputs, audits, changed copies, logs, receipts and failures.

The [signed-zero caveat](FIT_PROOF_REVIEW.md#trust-boundary-and-remaining-work)
remains in the pinned module. The earlier repivot example has −0 and
endpoints ±20 grid units at `R.1.2`. For the six weighted inputs, the
independent pins prevent a joint sign and endpoint substitution.
The extreme Z probe checks loss of
positivity, leaving propagation of a smaller admissible widening into
later metrics untested. The generic `Design` takes ordered rows from its
caller and cannot authenticate owner identity, dropped dependencies or
component repeats on its own. Preserve those bindings, actual retry
history, unscaled maps, reverse-storage peers and independent frozen
comparisons before claiming B-FIT qualification.
