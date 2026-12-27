# Implementation review of the one-face contact trial

27 December 2026 UTC · Claude · source review of
`9fa1d9a21b8e9abc9db258b9777255cafe384ed6`. Codex wrote the packet, the
input review and the implementation. I took no part in them. I read the
sources by hand and ran no test before this decision.

**Allow the preflight, then the 17 separate cases.** I found no blocking
defect. The packet, the geometry fixture, `mhd-core` and `moving-mesh`
are unchanged since the reviewed packet at `79d63c45`.

| Reviewed object | SHA-256 |
| --- | --- |
| [`main.rs`](../../../crates/mhd-vector-pot/tests/bounded_wall_face/main.rs) | `926ffa679d63f1eb79c45a2816384c29755ca0ba64fedb846ee7429d1f93f677` |
| [`binding.rs`](../../../crates/mhd-vector-pot/tests/bounded_wall_face/binding.rs) | `77780b2b810b8051d0a647d9b6c2df47ce2adc47dcc3539da35bc2c446a6e6b4` |
| [`trial.rs`](../../../crates/mhd-vector-pot/tests/bounded_wall_face/trial.rs) | `af8bbbc7b1f339d0cf282718644542e9c6a05b9e1de887db13671197c5bbf390` |
| [`oracle.rs`](../../../crates/mhd-vector-pot/tests/bounded_wall_face/oracle.rs) | `c705d99d12960a2e0f36a66ec33190f8baeabdf483487cd56b435f95312c28a4` |
| Source archive | `7f22ba2c4b6fc85829d102df4d82d4132014e20efe9acd88a6897f3e6ff7929c` |
| Linux release test executable, rustc 1.101.0 | `6c484e8f3bae57d62f48f339c1e851b45b97207f0f3d3026de5287e605740281` |

## What I checked

- **Geometry.** The face area, normal, offset and handle come from the
  second of two real builds. The expected values appear only in the oracle.
  All six incidences are checked once, and the first build supplies the
  stale handle and epoch.
- **Binding.** The preimage follows the packet's field order and must have
  555 bytes. The trusted digest is taken before a case changes anything.
  After a solve, the request and the returned incident are both hashed again.
- **Order of refusals.** The seventeen edits, actions, errors and counts
  match [`cases.json`](wall-face/cases.json). The stage swaps in the measured
  owner only for its comparison. The five wrong owners therefore reach the
  typed errors of `wall::solve`.
- **One exchange.** The lab flux is multiplied by area times weighted
  duration once and subtracted once. The two ledgers are applied to the
  journal, patch 0 and the global sums together.
- **Publication.** It recomputes impulse, torque and work from the traction.
  It then rebuilds the expected balance from the committed one and compares
  all bytes before replacing it.
- **Oracle.** The contact values, the u128 width and speed bounds and the
  budgets agree with the packet's literals.

## What the cases cannot show

`late_work` changes one ledger word, so it exercises only the first
publication check. The later impulse, torque, identity and balance checks
have no failing case. The packet's action list is compiled into the tests
and its bytes are pinned, but the list itself is not parsed. The trial uses
one cell, one contact face and a disposable balance. It supplies no evidence
for a reconstructed wall field, a moving stage, a restart or a galaxy.
