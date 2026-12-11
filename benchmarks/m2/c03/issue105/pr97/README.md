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

## Measured parity and replacement

| 16-thread paired replay | Original evolved seconds per step | PR #97 evolved seconds per step | Speedup | Original native prefix |
| --- | ---: | ---: | ---: | --- |
| Baseline | 11.994 | 2.928 | 4.10× | 32-thread pinned run and 8-thread C03 archive |
| Pressure weight one | 11.704 | 2.784 | 4.20× | 32-thread pinned run |
| Gas-only van Leer | 11.519 | 2.609 | 4.42× | 32-thread pinned run |

All three mode pairs had exact clocks, native stage records, stage ledgers,
complete scientific checkpoint payloads and terminal field exports. They
also passed the detailed 8³ exchange audit comparison and rejected the
original archived checkpoint in the ordinary resume path. See the
[verified parity and switch receipt](parity-receipt.json) for the phase hashes,
stage timing samples, input identities and held submission records.

Slurm accepted 1662 and 1663 on hold before the authorized cancellation of
1655 and 1656. The replacements were released at 18:31 UTC. Both use the
verified PR #97 binary, 16 CPUs and 20 GiB on pilot. Their wall limit is seven
hours. The evolved replays forecast approximately 4.75 and 4.45 wall hours.
The frozen case, comparator and 13 limits are the original ones. Each run
starts from its verified cycle-zero state because ordinary restart checks
bind checkpoints to the producing source and executable.
