# Independent source review of the Xm wall trial

**Allow the 17 exact cases after matching immutable preflight.** I reviewed
`9fa1d9a21b8e9abc9db258b9777255cafe384ed6` by source and checksum only.
I found no blocking discrepancy. I ran no builds, tests or jobs. The
outcomes and byte counts below are predictions for independent result review.

The [packet](wall-face/README.md) at
`79d63c45ab6a748deff4914f9e9eb7c4fc71fe6e`, the geometry and wall
sources and the specifications match the [input review](WALL_FACE_INPUT_REVIEW.md).
The trial adds documentation and four integration test files. In
[`oracle.rs`](../../../crates/mhd-vector-pot/tests/bounded_wall_face/oracle.rs)
the four embedded byte checks cover input, cases, oracle and analytic
geometry. Check the packet README separately at preflight. I also compared
the hand-transcribed constants, edits, action order and assertions to the
literals. File hashes alone cannot check that transcription.

## Measured face and sealed request

[`main.rs`](../../../crates/mhd-vector-pot/tests/bounded_wall_face/main.rs)
keeps two bounded `HalfSpaceOracle3` builds live with distinct epochs.
[`View::bind`](../../../crates/mhd-vector-pot/tests/bounded_wall_face/binding.rs)
checks the actual cell, incidence, handle and face identity, six distinct
boundary patches, positive orientation, no right cell or neighbour and
zero image and translation. The oracle checks both builds against volume
24, centroid (0,−1/2,−1), moment diag(8,18,32) and six analytic faces at
the fixture scales. Xm uses measured −eₓ, area 12 and distance 5/4. Adding
the offset (−5/4,1/2,−1) to (1/4,−1,0) gives the checked lab point
(−1,−1/2,−1). The old face actually goes through current epoch lookup.

I count 555 bytes in `View::preimage`. The NUL-terminated tag and raw
input hash take 45, domain through cell centroid offset 168, boundary
key through measured area 81, incident through weighted duration 217,
then fractions, dt, weight, slot and limits 44. Little-endian packing
puts counter 1 before namespace 6. Both handles, both areas, the owner
epochs and all binary64 bits including zero signs are covered. Epochs
are process-local. Seal creation precedes every edit.

[`Scratch::stage`](../../../crates/mhd-vector-pot/tests/bounded_wall_face/trial.rs)
checks handles and key, membership, geometry, raw quadrature, incident
and carried seal in order. Only the comparison copy substitutes the
trusted owner. The kernel receives the original request and separate
live owner, so the five owner mutations reach typed errors. On success
`Proposal::new` requires equal request and returned incident preimages
and verifies both digests against the seal.

## Contact and integrated budget

The conservative conversion checks energy density 71/16 from thermal
3/2, kinetic 89/32 and magnetic 5/32. Measured volume cross-checks the
literal opening integrals (24,48,−18,24,106.5) and tracer masses are
6 and 3/8. The contact assertions require unit root and bracket, no
probe, zero iterations, velocity bound and waves. Ordered pressure
endpoints in [1,2) enclose 37/32 with bit gap D satisfying
32·10¹² D ≤ 37·2⁵². For 1 < c < 2 and M = c·2⁵² the independent
u128 check 48(M−1)² < 95·2¹⁰⁴ ≤ 48M² selects the least binary64
ceiling for cf given cf² = 5/3 + 5/16. Both checks widen before products.

The relative cross product (−3/16,0,0) gives normal source +3/16 and
lab EMF (−11/16,−1/2,1). The outward x momentum flux is −37/32 and
energy flux goes from zero to −37/16 in the lab. Subtracting the returned
lab flux once with scale 12·(1/16)·(1/2) gives gas impulse (111/256,0,0),
face torque (0,−111/256,111/512) and work 111/128, with opposite support.
Mass, tracers and induction flux stay zero. The measured centroid arm
is used separately with bound 10⁻¹²·111/256 on each torque component.

## Expected routes and publication evidence

Counts are solve calls, successful stages and publications. I traced
the following routes through the test and the unchanged wall validator.

| Exact test names | Expected result in listed order | Counts | Final image |
| --- | --- | --- | --- |
| `contact_xm` | Ok | 1/1/1 | after_one |
| `old_handle` | Geometry EpochMismatch | 0/0/0 | opening |
| `key_cell`, `key_patch` | trial.key | 0/0/0 | opening |
| `owner_cell`, `owner_patch` | Wall CellMismatch, PatchMismatch | 1/0/0 | opening |
| `old_geometry`, `old_state`, `old_time` | Wall GeometryEpochMismatch, StateEpochMismatch, TimeEpochMismatch | 1/0/0 | opening |
| `offset_as_point` | trial.geometry | 0/0/0 | opening |
| `stale_field`, `stale_tracer` | trial.incident | 0/0/0 | opening |
| `same_product` | trial.quadrature | 0/0/0 | opening |
| `bad_digest` | trial.digest | 0/0/0 | opening |
| `duplicate_staged` | trial.duplicate | 1/1/0 | opening |
| `duplicate_published` | trial.duplicate | 1/1/1 | after_one |
| `late_work` | trial.support_work | 1/1/0 | opening |

Scratch clones the committed set. The synthetic [G,7,12] prefix has
input provenance and an empty receipt. The [G,8,13] entry uses the
incident seal and slot zero. Neither retry solves twice. Publication
checks signed support work first, then reaction, identity, physical
increments and full bytes against reapplication to a clone before the
move. The separate balance assertions require x momentum 48.43359375,
energy 107.3671875, cumulative Xm and global gas impulse 143/256 along
x, torque (0,−143/256,143/512), work 143/128 and zero other patches.

I count 1443 fixed bytes, 201 per journal entry before receipt and 49
per applied ID. The contact receipt is 1089 bytes including its returned
preimage and absent-probe flag. Expect **1693 opening bytes and 3032
staged or published bytes**. The second entry starts at offset 852.
In `late_work` only byte 1012 (zero-based) changes as support work
flips from −111/128 to +111/128. The receipt begins at 1053 and stays
intact. Every committed image in this case must equal opening.

Reapplication shares `Proposal::apply`, the balance oracle checks receipt
presence without decoding it, and `saved` refreshes after publication.
Independently hash and decode the raw witnesses. Compare stage with
the successful publication and final bytes, including every boundary
after the published duplicate begins. Check all unchanged boundaries
against their preceding image. Retain `CARRIED`, `HANDLES` and every
available preimage. Only `old_handle` should lack `offered`.

Follow the [trial preflight](WALL_FACE_TRIAL.md) with the locked Linux
release executable and exact 17-name inventory. Run one concurrent
REANA workflow per case with one CPU, one thread per runtime, 2 GiB and
300 s. Require one selected passing test, matching typed outcome and
counts, complete logs and witnesses. Preserve failed or partial evidence.
This scope ends at a disposable fixed-face budget. Reconstruction,
field evolution, restart and galaxy use remain unqualified.
