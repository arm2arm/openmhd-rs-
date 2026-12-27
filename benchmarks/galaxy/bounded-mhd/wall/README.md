# Conducting wall pressure references at fixed geometry

**27 December 2026. All 252 independent scalar calculations completed.**
These are the target states for a perpendicular ideal-MHD Riemann problem
at a slip wall. They describe the wall at rest relative to the box, with
γ = 5/3, code permeability one, incident density and thermal pressure one.
They omit the candidate flux, moving mesh, gravity and stellar sources.

<!-- replay: python3 collect.py -->
| Contacts | Fans | Shocks | Vacuum gaps | Thresholds | Positive edge distances | Negative |
|---:|---:|---:|---:|---:|---:|---:|
| 18 | 90 | 72 | 36 | 36 | 9 | 27 |

The 180 regular cases have positive density, thermal pressure and total
normal stress. The receding example `recede-xp-0` gives a positive stress
of 0.2491837794. The predicted raw mirrored HLL traction is negative for
that example. Keep the two quantities separate. The nominal compression
by two gives ρ = 2, p = 3.5325 and total stress 3.7925 to printed precision.

Each of the 36 rounded near-vacuum inputs has the sign predicted by the
[separate literal review](REVIEW.md#edge-signs-and-rejection). The
positive distances are smaller than the solve tolerance. **All 36 must
reject as unresolved**, in addition to the 36 resolved vacuum rejections.
These are expected decisions for a future solver. The reference label
alone cannot verify a typed rejection or unchanged ledgers.

## Provenance and replay

* The [input packet](REVIEW_INPUTS.md) and [independent calculation](reference.py)
  come from `c54ead60`. The [single-case runner](oracle_job.sh) was frozen
  at `f0910f6b`. The [input review](REVIEW.md) is `19f01cfc`.
* The first preflight failed before the numerical step when the workflow
  template parsed the shell exit-status expression. Moving that expression
  into the sealed runner fixed submission. No reference case used the first
  package. The successful preflight regenerated all literals byte for byte.
* The REANA package SHA-256 is
  `c0c7e921eebd1f78800d884e496365e6e6d7b08d44d051f8d9fb8cd33024d143`.
  Each `om-wall-c0c7e921-CASE.1` ran with Python 3.11.6 in the project
  image pinned by digest `aebd7911df9e1e97ad67d15f4c32ab23996000282183fad3bf7a480756522bd7`,
  one requested CPU, one thread, 2 GiB and a 300-second timeout. The
  first CASE is `preflight`, the others are the literal names. Seven
  interrupted uploads were completed in their existing workflows. One
  failed creation was repeated after verifying absence. All 253 receipts
  have status zero, with one run per name.
* The [raw JSONL](references.jsonl) retains the full decimal strings in
  literal order. Its SHA-256 is
  `96c43c45438a8eaa8eeb258f81cb674043cd0463653df927520d5cb7e7587bf5`.
  [Receipt hashes](receipts.jsonl) record case, receipt and progress
  SHA-256 in that order. The [collector](collect.py) verified input hash
  checks, recorded workflow names, terminal states and receipts before
  extraction. Replay the signs, counts and scalars with `python3 collect.py`.
  Reproduction from the original download tree takes its root as a single
  argument in a fresh directory without the two generated archives.
* Both decimal precisions must agree within 10⁻⁸⁵ on every reported
  quantity. The [candidate comparison](POLICY.md) still requires its own
  independent review and 263 separate observations, including eleven
  extra faults. The scalar archive does not qualify B-WALL or M2d.

## Wave-speed comparison controls

The [source review](../WALL_CORRECTION_REVIEW.md) applies to the
correction at `6916bf12`. On 27 December 2026 its separate immutable
preflight and six control workflows completed with the same REANA image
and resource requests as above. The [full receipts and output](signals.json)
have SHA-256 `a5e68fdd1a2d80701f2c4ba3d5f6faa7c5dce82fee95cbbbcd2ad78ca800ef1d`.
The preflight package matched the independent review. The seven source
and data hashes in every receipt and each progress hash matched.

The independent reduction checked all 252 scalar rows. The largest scaled
traction discrepancy was 3.45 × 10⁻⁹⁴. The valid contact passed. The
undersized contact speed, reversed pair, ordered nonzero contact waves
and underestimated fan bound were rejected for their intended reasons.
This permits work on a prescribed isolated wall face. The 263 candidate
observations and independent source and rollback checks remain outstanding.

## Prescribed-face engineering tests

The [isolated Rust routine](../../../../crates/mhd-core/src/wall.rs)
returns one proposed exchange given the owner, signed axis, wall speed,
geometry, time weight and primitive state. It has no access to mutable
galaxy cells or ledgers. It uses t for fans and x throughout shock
pressure evaluation. The [sign calculations](../../../../crates/mhd-core/src/wall/predicates.rs)
clear positive denominators and use dyadic expansions when the two
outward bounds overlap. The pressure and speed limits apply in the
incident units. Contact uses the least enclosing binary64 fast speed.
The physical EMF and the zero induction flux are distinct observables.

The [tests](../../../../crates/mhd-core/tests/wall.rs) ran separately on
REANA after the binary digest and test list were checked there. Each used
the image above, one CPU, one thread, 2 GiB and 300 s. Built with Rust
1.101.0, LTO disabled, using
`cargo test --locked --release --no-run -p mhd-core --test wall`.
The [archive](unit.json) includes the source and binary digests,
per-case scripts, full outputs, receipts and workflow names. Its test
count does not include the preflight.

<!-- replay: python3 unit_report.py -->

| Source | Listed | Passed |
|:---|---:|---:|
| `8b829bcd` | 13 | 13 |
| `99789b2c` | 18 | 18 |

The [source review](../WALL_KERNEL_REVIEW.md) found two errors outside
the initial fixtures. At an incoming speed of 2⁻⁴³, the original speed
formula can underestimate a weak shock speed by about 31%. In a large
tangential boost, subtracting and then adding the wall velocity can erase
the laboratory EMF. The [corrected observations](unit-corrected.json)
include three weak gas shocks, the unrepresentable relative velocity and
the resolved laboratory slip. The revised solver cancels x analytically
in the wave speed and checks its enclosing width. It uses the incident
lab tangential velocity directly and rejects excessive subtraction error.
The mixed contact test now checks the unique upward speed by integer
squaring. No reference case, scientific threshold or prior archive changed.

These are engineering tests at fixed geometry. A separate harness still
needs to measure the raw mirror solvers and committed bytes and compare
all registered cases. The galaxy driver does not call this routine.

## Candidate measurements

The [independent export review](../WALL_EXPORT_REVIEW.md) covers the
adapter and serial wall solver at `cd6c23e3`. The x86_64 Rust 1.101.0
release build of `wall-measure` (LTO off) has SHA-256
`9cd5091034d77ea4f30dedb8a55e8a566211a154ccd6bff59cb7de2a3a2597dd`.
Preflight `om-wall-run-cd6c23e-preflight.1` verified that executable,
the [adapter](observe.py) and all [263 serialized requests](requests.jsonl)
against the frozen input digest. Its pilot SHA-256 is
`9fc0adfcc5c6fb38ef5d325eb5c5b4622086beda2a441a0d5e122ac13b61aa82`.
Each request has a separate workflow with one CPU, one thread, 2 GiB and
a 300 s timeout.

The [snapshot](exports-pending.tar.xz) at 10:20 UTC on 27 December
includes the original output archives, scripts and receipts, with an
[index](exports-pending.json). The service reported a database submission
failure for `ten-xp-2` despite complete measurement files. A separate
workflow repeated its exact packet after confirmed terminal failure.
All ten files matched byte for byte. Both outputs are retained. The
workflow for `minus-xp-0` was still pending without a start time.

<!-- replay: python3 exports.py --pending -->

Archived 262 of 263 measurements. Missing minus-xp-0. No comparison verdict.

The [collector](exports.py) keeps this snapshot separate from the complete
candidate stream. The latter requires all requests before the checks in
[check_exports.py](check_exports.py). Use a new immutable preflight, then
one workflow each for `snapshots`, `complete`, `small`, `reversed`,
`nonzero` and `low-fan`. The snapshot check independently assembles the
owner and primitive bytes and both journal records. It compares all
rollback bytes, the raw vectors, signed intermediate pressures, HLL
fallbacks and the adapter output. The other five jobs exercise the full
reducer on the original stream and four damaged copies. An unfinished
observation, unexpected failure or missing negative control holds release.

The original `minus-xp-0` remained pending without a start or a job.
REANA declined the stop request. One new submission of the identical
workflow and packet, `om-wall-rescue-cd6c23e-minus-xp-0.1`, returned
the measurement. The [complete archive](exports.tar.xz) and its
[index](exports.json) retain a single result per case. The collector
checks the retry against the initial packet and workflow before sealing.
The ordered [stream](candidates.jsonl) has SHA-256
`c032405ec363858c4e8c7b277f3a51bdc9ba8a38cdc55ca28532852cf1b67391`.

<!-- replay: python3 exports.py -->

Verified 263 exports against the pinned requests and original receipts.

## Physical wall solutions on the prescribed faces

The [comparison archive](comparison.json.xz) retains the preflight and
six follow-up workflows, their submitted scripts, receipts and original
compressed result files. Each job requested one CPU and 2 GiB. One
interrupted download resumed from the completed workflow.

<!-- replay: python3 comparison_report.py -->

All 263 exports matched, with 180 solutions and 83 byte-preserving rejections.
All 120 boost and 150 rotation checks passed. All four damaged streams were rejected.
The largest scaled pressure bracket width was 9.00490E-13 against 1E-12.

There were 72 shocks, 90 expansion fans and 18 contacts. The independent
snapshot check reconstructed the initial states and ledgers, including
the 83 refusals, and verified the raw vectors, 252 mirror cases and 144
fallbacks. The four deliberately damaged streams tested an undersized
contact speed, reversed waves, a nonzero contact wave and a fan speed.
The narrow margin on pressure bracket width is worth retaining when
testing new states. These checks cover one prescribed face at a time.
The fitted magnetic wall trace and a conservative update on a moving
galaxy mesh still require their own tests.
