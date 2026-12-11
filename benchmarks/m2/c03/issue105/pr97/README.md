# PR #97 performance port for the matched fixed vortex

The candidate applies the stationary and row-exchange parts of
`529d5e36d41bbf721b8956a190d0655effc6d41c` over the exact patched
`dea3a7c4c3fc00e6823184422c6573a63faa9703` solver. The two binaries in the
paired test share the same diagnostic replay code. The comparison exercises
the original solver as well as pressure weight one and gas-only van Leer PLM.

The keyed sweep catalog enumerates union faces in ascending `FaceKey3`
order. The row catalog traverses that order when it builds each owner's
incidence list. Its face pass applies the original geometry correction
independently, then its owner pass runs the same signed Neumaier updates in
the same order, including absent endpoint faces and the original self-face
rule. Cell and face epoch IDs gate indexed reads. Other cases retain the
canonical keyed lookup. `parallel::overlap` computes independent keyed maps
and cell rates concurrently. Face solutions and finite-volume induction
scatter retain the original commit order. Both cached sweeps require the
same `Arc` epoch and identical timestep words, with no rebuilt epoch that
step. The ordinary driver has no checkpoint cache state.

The 64³ cycle-zero export is checked against the exact archived words. Each
fresh prefix is compared to the 32-thread native records and scientific
checkpoint payload from the live executable. The baseline also matches the
original archived C03 record. Two 8³ stages per accepted step carry the
original detailed face and owner audit records. The 64³ evolved replay starts
from the original step-4098 state. That read-only copy changes its two
fingerprints and is resealed from a verified checkpoint. The standard
loader then verifies the carried baseline witness under the baseline
selector. Only after ingestion does the replay rebuild face rates for its
chosen variant. It advances eight steps and emits native stage, ledger,
conserved-state, A, phi, B and checkpoint bytes for comparison. Each test
checks that the standard resume command still rejects an old checkpoint.

The replacement launcher separately verifies both old job identities and
both held submissions, after all parity receipts pass. Replacement runs
start at cycle zero and use the exact binary tested in the paired replay.
The original accuracy limits and CT tables remain pinned in the parent
experiment.
