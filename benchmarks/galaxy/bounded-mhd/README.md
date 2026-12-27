# Fixed boundary references for the isolated galaxy

27 December 2026 UTC. These reference calculations use prescribed data in
a conducting slip box. No fluid step, gravity, cooling or star formation
was run. The [5× galaxy resolution measurements](../stellar-winds/magnetic/README.md)
are independent of these controlled examples. The [boundary gates](../../../docs/galaxy/BOUNDARY_MHD_SPEC.md)
still apply before any evolution.

## Records and replay

Each family in [records](records/) has one xz-compressed tar archive and
one JSON index. The index gives the archive SHA-256 and maps each REANA
workflow name with its run number to the registered result type, reference
SHA-256 and receipt SHA-256, in that order. The archives include the
preflight, reference files and receipts. To verify the inventory, inputs,
results and applicability checks without executing a solver, run
`python3 -B records.py FAMILY` here for each family below.
The optional second argument is a private tree of downloaded cases for
first collection only. An existing archive is never overwritten.

Every job ran separately with a request and configured limit of one CPU, one thread
and the image pinned at SHA-256
`aebd7911df9e1e97ad67d15f4c32ab23996000282183fad3bf7a480756522bd7`.
The adapter disabled caching, verified the compressed input on the worker
and matched the completed workflow, output and receipt before collection.
Interrupted transfers were recovered from scheduler state. Only complete
receipts and matching results count. The CPU cgroup reported `max 100000`,
so the receipts alone cannot establish hard enforcement of the CPU limit.

## Auxiliary velocity and wall reflection

The [independent literal review](auxiliary/LITERAL_REVIEW.md) covers
`5f6be12a`. The original common-denominator lookup error remains in the
history of `10b6bd28`. Separate workflows `om-aux-6e718766-preflight.1`
and `om-aux-6e718766-reducer-check.1` verified the imports and both
rejections alongside the positive reducer control. Each job used 2 GiB and
a 300 s timeout. Five interrupted kernel uploads resumed before execution.
The [kernel review](auxiliary/kernel-review.json) approves only the grid
references. All 137 outcomes match, including all 19 deliberately invalid
or unresolved cases. All 52 sets of image keys agree with their literal
lists. The 64 images of the central corner example give unit denominator
and zero normal numerator on each of its three walls.

<!-- replay: python3 records.py kernel -->

| Family | Reference disposition | Count |
|:---|:---|---:|
| kernel | AuxiliaryImageBoundaryUnresolved | 2 |
| kernel | AuxiliarySupportUnresolved | 3 |
| kernel | reject-mutant | 13 |
| kernel | reject-plane | 1 |
| kernel | value | 118 |

### Grid references

The [partial archive](records/grid-pending.tar.xz) from 27 December at
10:13 UTC contains 32 of 33 grid references and both prerequisite
receipts. All 32 outcomes agree with the registration. One interrupted
upload resumed on its original workflow. Another creation was retried
after two service checks confirmed that no workflow existed. Both ran
as run 1. The service still listed `om-aux-6e718766-stale-chart-sha256.1`
as pending, with no start time or logs. Stop requests for that unstarted
job were declined. Its chart digest rejection was unobserved at that time.
The full `grid` verifier still requires all 33. This snapshot cannot
release an auxiliary operator or substitute for a candidate comparison.

<!-- replay: python3 records.py grid-pending -->

| Family | Reference disposition | Count |
|:---|:---|---:|
| grid-pending | rebuild-identical | 1 |
| grid-pending | rebuilt | 1 |
| grid-pending | reject-cache | 11 |
| grid-pending | reject-coarsening | 1 |
| grid-pending | requested-grid | 3 |
| grid-pending | value | 15 |

After the original remained pending for more than two hours, the
unchanged workflow and packet ran as `om-aux-rescue-6e718766-stale-chart-sha256.1`.
The receipt confirms the expected cache rejection for the stale chart.
The [complete archive](records/grid.tar.xz) and [index](records/grid.json)
retain one outcome per case. Any later original is separate evidence.

<!-- replay: python3 records.py grid -->

| Family | Reference disposition | Count |
|:---|:---|---:|
| grid | rebuild-identical | 1 |
| grid | rebuilt | 1 |
| grid | reject-cache | 12 |
| grid | reject-coarsening | 1 |
| grid | requested-grid | 3 |
| grid | value | 15 |

The [independent archive review](AUX_RESULTS_REVIEW.md) checked all
137 kernel and 33 grid references, including the recovered stale chart.
These are inputs for a fixed-geometry implementation. The compiled
auxiliary velocity and moving stage still require validation.

## Physical wall exchange

The [prescribed wall tests](wall/README.md) exercise the Rust solver on
263 cases, with 180 solutions and 83 byte-preserving refusals. The
[independent review](WALL_RESULTS_REVIEW.md) covers the recovered expansion
fan, boost and rotation comparisons, ledger checks and four damaged
streams. The [one-face trial](wall-face/README.md) next binds a prescribed
contact to the signed incidence of an actual bounded Voronoi mesh.
Neither test supplies the magnetic trace from a reconstructed galaxy.

## Constrained fits

The [source review](FIT_REVIEW.md) applies to `92dfb616`. Preflight
`om-fit-4b4a48cd-preflight.1` produced receipt SHA-256
`67683f55aceb56455b547e30d086a95da10a8e395cc5c489cee565cdaaf132d1`.
Each case used 4 GiB, a 900 s timeout, CPython 3.11.6 on x86_64 and the
pure Python backend of mpmath 1.3.0 from the wheel with SHA-256
`a0b2b9fe80bbcd81a6647ff13108738cfb482d481d826cc0e02f5b35e5c88d2c`.
One interrupted upload resumed and incomplete downloads were retrieved.

All 225 outcomes agree with the registration. Each of the 172 physical
maps took its first two-ring, 4h support. Reversing the input order left
each reference byte-identical. Across their nonempty QR stages, the
largest upper bound on the condition number was below 28,932 and the
smallest lower bound on the pivot ratio exceeded 0.000215. The 257-owner
controls rejected both fits. The archive digest is
`3eeb5293cb310e10be49a66260d9218aabfc977deb0c13cc5d543e0bbf2a4a28`.
This review authorizes the ten adjoint references. The
[comparison review](FIT_CORRECTION_REVIEW.md) identifies additional
conditions for a candidate export, including a zero physical affine offset.

<!-- replay: python3 records.py B-FIT -->

| Family | Reference disposition | Count |
|:---|:---|---:|
| B-FIT | BoundaryQRDecisionUnresolved | 4 |
| B-FIT | BoundaryResolutionUnresolved | 22 |
| B-FIT | BoundaryStencilCapacity | 2 |
| B-FIT | admissible | 5 |
| B-FIT | condition | 1 |
| B-FIT | map | 189 |
| B-FIT | rank-ratio | 1 |
| B-FIT | zero-scale | 1 |

## Transposes and cleaning energy

The ten jobs used the same fit preflight and resource settings. Both
weighted transpose pairings agree at printed precision in all six mesh
cases. The only visible difference between the instantaneous energy
derivative and the predicted value is −4.79 × 10⁻⁹³ on graded8 with
zero damping. The diagonal equals the recorded matrix diagonal throughout.
In the four synthetic cases the last column is respectively active,
fixed with a rejected nonzero right-hand side, unresolved near zero,
and fixed at zero. The [archive](records/B-ADJOINT.tar.xz) SHA-256 is
`c3a0540db1f7f13fff06a4b2a6077cf9e0fece30bd144c5deecfdccb005bfbee`.
These results cover reference algebra. The [map review](FIT_REVIEW.md)
and [comparison rules](fit-comparison/README.md) still govern production
operators and their comparisons.

<!-- replay: python3 records.py B-ADJOINT -->

| Family | Reference disposition | Count |
|:---|:---|---:|
| B-ADJOINT | UnresolvedProjectionObservable | 1 |
| B-ADJOINT | admissible | 2 |
| B-ADJOINT | map | 6 |
| B-ADJOINT | zero-column-rhs | 1 |

## Can the comparison detect bad exports?

The [first revision](FIT_CORRECTION_REVIEW.md) could accept a spurious
normal magnetic field from a small affine offset. The [independent review
of the correction](FIT_EXACT_REVIEW.md) covers `bc87365b` and all 235
reference bindings. This was the version used for the comparison controls.
Preflight `om-fitck-cf65f5f6-preflight.1` produced receipt SHA-256
`07a7882c3f770d7a5d2431d26fb23eaa26592a4191f85a792a4a312688cd9531`.
The jobs used the fit image and resource settings above. One interrupted
upload resumed on its original workflow.

Each workflow first compared an unaltered reference copy. All such
comparisons succeeded. The comparison then rejected every deliberately
damaged copy for the registered reason. This covers the 36 original and
14 additional mutations, including the affine offset and two encodings
of tiny input differences. The [receipts and reports](records/controls.json.xz)
and [replay](control_report.py) bind these controls to their reference
hashes. No compiled fit or adjoint candidate was evaluated.

<!-- replay: python3 control_report.py -->

| Family | Distinct references | Faults detected |
|:---|---:|---:|
| B-FIT | 12 | 32 |
| B-ADJOINT | 7 | 18 |

The [independent control review](FIT_CONTROLS_REVIEW.md) confirmed these
outcomes and found that a failed attempt could include an unused nested
map. A separate export check is required before comparing a compiled
candidate. The [submission audit](control_workflows.py) reconciles the
private submission packets and downloads with the control archive,
including the original preflight, map inputs and both families of
reference outputs. The [public record](records/control-workflows.json.xz)
retains status, times, image digest, requested resources, wrapper bytes
and member hashes. It excludes the registry and third-party wheel.

<!-- replay: python3 control_workflows.py -->

All 51 finished workflows match their submitted packets, wrappers and archived outputs.

The submitted shell checks the packet hash before extraction. It sends
that check to the job log, outside the receipt. This ties the local
packet to the submitted command without providing an independent remote
packet receipt. The CPU request and limit each say one. The reported
cgroup value `max 100000` does not confirm that the limit was enforced.

## Fixed-geometry implementation

The [O1 support module](../../../crates/moving-mesh/src/three_d/bounded.rs)
gathers real neighbours in a closed box. The [O2a trace module](../../../crates/moving-mesh/src/three_d/bounded/trace.rs)
forms wall rows and checks exact dependency certificates before the
floating-point QR. The [O1 controls](SUPPORT_KERNEL.md) and
[trace controls](TRACE_KERNEL.md) are separate from the 225 complete
fit comparisons.

The [QR module](../../../crates/moving-mesh/src/three_d/bounded/qr.rs)
factors the [literal matrices](QR_KERNEL.md) with a fixed binary64
pivot order and outward error bounds. It refuses to apply an inverse
to a rejected fit. The [independent review](QR_KERNEL_REVIEW.md)
covers nine isolated controls on `6a009612`. It identifies a conservative
comparison for 1/7 in one test. Wider use requires exact cross-products
for that check and propagation of the original rational inputs and
intervals through the weighted design. The full operator, its adjoint,
moving projection and coupled galaxy step remain open.

The [O1 review](SUPPORT_KERNEL_REVIEW.md) identified a test which
could accept an inexact dyadic coefficient. Revision `0539e31f` requires
exact equality on those terms. The [trace review](TRACE_KERNEL_REVIEW.md)
required a lossless conversion check before comparing sparse rows.
Revision `21e425e5` adds it. Keep the first build attempts separate.
No earlier executable may satisfy a corrected test.

The [build records and scripts](records/serial/) use rustc 1.101.0,
locked release mode, offline dependencies and LTO off. The test target
is `-p moving-mesh --test bounded_support` for O1 and `-p moving-mesh
--lib` for O2a. Each preflight and each selected test requests one
CPU and 4 GiB. [Receipt verification](serial_controls.py) checks the
solver and source digests, test inventory and one exact selected test
per completed job. Preflight alone supplies no numerical verdict.

<!-- replay: python3 serial_controls.py owners --build-only -->

The neighbour selection preflight verified all 8 test names and the executable digest.

The [owner receipts](records/serial/owners.json) were retrieved after
the initial polling window ended. No repeat submissions were needed.

<!-- replay: python3 serial_controls.py owners -->

All 8 individual neighbour selection controls passed on the preflighted binary.

<!-- replay: python3 serial_controls.py trace --build-only -->

The trace preflight verified all 7 test names and the executable digest.

The [trace receipts](records/serial/trace.json) cover the corrected
coefficient checks and the exact row dependencies on fixed geometry.
They do not establish numerical conditioning or a magnetic fit.

<!-- replay: python3 serial_controls.py trace -->

All 7 individual trace controls passed on the preflighted binary.

The [QR preflight](records/serial/qr-preflight.json) used the library
test target on the third, separately built executable.

<!-- replay: python3 serial_controls.py qr --build-only -->

The QR preflight verified all 9 test names and the executable digest.

The [QR receipts](records/serial/qr.json) cover both unscaled inverse
controls, rank and condition decisions, and the five decision injections.
The scaled-fit submission lacked its final acknowledgement. Its original
run completed and the returned receipt verified.

<!-- replay: python3 serial_controls.py qr -->

All 9 individual QR controls passed on the preflighted binary.

The [exact observation stage](DESIGN_KERNEL.md) uses the [dyadic
design module](../../../crates/moving-mesh/src/three_d/bounded/design.rs)
to build the weighted fit inputs and check rank before rounding.
It rejects a chart that cannot exactly represent the scaled geometry.
The [design review](DESIGN_KERNEL_REVIEW.md) requires all eight
owner controls, all seven trace controls and the [design
preflight](records/serial/design-preflight.json). These were verified
before the design controls were submitted. The synthetic mask order
in the unit cube tests is distinct from the original packet's ID order.

<!-- replay: python3 serial_controls.py design --build-only -->

The design preflight verified all 7 test names and the executable digest.

The [seven input receipts](records/serial/design.json) show full
rank for the thin case despite the loss of information that rounding
its squared weight would cause. The separate condition test must
still reject that case.

<!-- replay: python3 serial_controls.py design -->

All 7 individual design controls passed on the preflighted binary.

### First combined coefficient maps

The [fixed-support implementation](../../../crates/moving-mesh/src/three_d/bounded/qr/weighted.rs)
uses the original observation and constraint numerators. It applies the
two condition checks before forming the map from real cell samples to
polynomial coefficients. The [registration](WEIGHTED_KERNEL.md) includes
two unit-cube corner maps, an interior polynomial test, rank and
conditioning failures and rational conversion. The nine QR controls
repeat on this executable with the exact 1/7 comparison. The
[preflight](records/serial/weighted-preflight.json) checks the source
and executable hashes and the test names.

<!-- replay: python3 serial_controls.py weighted --build-only -->

The weighted preflight verified all 15 test names and the executable digest.

The [source review](WEIGHTED_KERNEL_REVIEW.md) held `thin_map`.
The original binary64 enclosure already includes a dependent column
after the first reflection. This could safely refuse the map but
could not prove the registered rank-ratio verdict. That test did
not run on this revision. One interrupted upload resumed on the
same workflow. The [fourteen receipts](records/serial/weighted.json)
cover the other five new tests and the nine QR controls.

<!-- replay: python3 serial_controls.py weighted -->

Of 14 executed tests on the weighted build, 14 passed and 0 failed.
- `scalar-map` maximum absolute entry error 5.02672658454722516e-16
- `vector-map` maximum absolute entry error 5.49941451033996033e-16
- `interior-map` maximum absolute entry error 7.32053306862212594e-16

### Can the thin fit be rejected for the right reason?

The [directed arithmetic](../../../crates/moving-mesh/src/three_d/bounded/qr/directed.rs)
uses a separate interval for the exact expression with the chosen
pivot order. The [repair](DIRECTED_KERNEL.md) retains binary64 for
the calculation and uses multiples of 2⁻²⁸⁸ for the proof, with a
bounded range. The [review](DIRECTED_KERNEL_REVIEW.md) lifted the
hold on the thin control. The [new preflight](records/serial/directed-preflight.json)
includes the 15 original names and four additional arithmetic checks.

<!-- replay: python3 serial_controls.py directed --build-only -->

The directed preflight verified all 19 test names and the executable digest.

The [complete receipts](records/serial/directed.json) bind each test to
the corrected release executable. Three interrupted uploads resumed
in their original workflows. The scaled-fit submission lacked its
final acknowledgement and its original run returned the receipt.

<!-- replay: python3 serial_controls.py directed -->

Of 19 executed tests on the directed build, 19 passed and 0 failed.
- `scalar-map` maximum absolute entry error 5.02672658454722516e-16
- `vector-map` maximum absolute entry error 5.49941451033996033e-16
- `interior-map` maximum absolute entry error 7.32053306862212594e-16
The thin attempt gave a final pivot ratio in [1.37107187115560797e-17, 4.85372506643100153e-17] and a condition lower bound of 7.97940405193833120e16.

The tenth pivot is positive, yet even the upper bound on its ratio
is below the required 10⁻¹⁰. The fit correctly refused this thin
geometry. The condition number also exceeds the limit of 10⁸.
The three map errors are unchanged from the earlier build.

This checks the isolated solver. Before exporting the full set of
225 cases, the proof must also enclose the independent decimal
replay at each step, propagating its outward rounding separately
from the pivot scores. The fit comparisons, adjoints, projection
and moving magnetic step remain open.

### Can independent arithmetic check the compiled decisions?

The [binary64 writer](QR_WITNESS.md) exports the score bits and two
signed endpoints at each step of the factorization. The [source review](QR_WITNESS_REVIEW.md)
required a separate check of the originating executable, inputs and
number of values. The [Rust archive](records/serial/witness.json.xz)
binds the unmodified files to their test names, release binary, preflight
and individual receipts. It includes the six weighted tests selected
with `--ignored`.

<!-- replay: python3 witness_report.py witness -->

All 13 Rust controls passed. All 11 emitted witnesses match the registered cut and metric counts.

The [independent packager](fit-proof/README.md) propagates the full
decimal intervals through each factorization. For example, even an
exact square root of one has a nonzero interval in the independent
decimal replay. The packager must preserve that width in later steps.
The [review](FIT_PROOF_REVIEW.md) requires external input pins. All
42 controls used the same five original compiled files and the three
source files pinned in the import preflight. The [control archive](records/serial/proof.json.xz)
includes the altered inputs, reports, factors and receipts.

<!-- replay: python3 witness_report.py proof -->

The 42 proof controls gave eight passes and 34 rejections for their registered reasons.

### Chaining the wall constraints and weighted fit

The [next check](fit-chain/README.md) carried every submitted null
basis interval from the wall constraints into the weighted factorization.
The [independent review](FIT_CHAIN_REVIEW.md) checked six original
Rust outputs. Preflight on the same image produced receipt SHA-256
`84896350ef18e92a22482a7ee78ae1eba7c6e59c222667ccd59306b7dc68cb75`.
Each of the nine jobs used one CPU, one thread, 4 GiB and 900 seconds.
The [archive](records/serial/chain.json.xz) retains the original
inputs, altered copies, reports, controls and receipts, with SHA-256
`d5b7ea00b3bb12f0806723f6cd8a7031d4a4d183e8a7b72f4814f5583fa0e723`.

<!-- replay: python3 chain_report.py -->

All four weighted baselines matched. All five altered inputs failed for their registered reasons.

The scalar and vector corners and the interior fit were admissible.
The thin fit was correctly rejected on the pivot ratio. The five
changes exercised interval width, score, wall order, observation order
and a weight rounded to unity. The receiver initially counted the
Python version request as a second payload. It now checks both lines
against the submitted scripts. No scientific job was repeated.

The corners still use synthetic mask order. Before physical use,
check persistent cell order and retries, the effect of smaller interval
widenings on the final metrics, and the assembled maps against the
225 references and their reverse-order peers.

### Rejecting hidden maps

The [schema for 31 rejected cases](fit-export/README.md) restricts
both top-level and nested fields. Its [review](FIT_EXPORT_REVIEW.md)
also identified six unsuccessful attempts within four ultimately
successful cases. The [companion guard](fit-retries/README.md) covers
these six subtrees. Its [review](FIT_RETRIES_REVIEW.md) leaves the
final operator, sibling exports and numerical comparisons separate.
Use unmodified candidate bytes for both guards and the numerical
reducer. Structural controls alone cannot qualify a magnetic operator.

The [schema preflight](records/export-preflight.json) used CPython
3.11.6 on the image above with one CPU, one thread and 4 GiB. Its
receipt SHA-256 is `4c437e4ad41299f83581b6840a4825476c8535f734d37f8469d2e1e43e426976`.
The [audit](export_records.py) checks the source, registry and reference
pins, the packet and wrapper hashes and the exact list of control IDs.

<!-- replay: python3 export_records.py preflight -->

The schema preflight binds 31 rejected cases and 76 controls, including 42 intended rejections.

The outcome of this preflight concerns the inventory only. To establish
the results of the controls, require all baseline and tested bytes,
including the altered reference where used, and one matching finished
workflow per case.

The [partial archive](records/export-pending.json.xz) preserves the
receipts available on 27 December at 11:26 UTC. Counts below refer to
that snapshot only. A workflow without a returned control report has
no verdict. The full audit still requires all 76 cases.

<!-- replay: python3 export_records.py partial -->

Of 76 controls, 65 have verified receipts, with 33 allowed exports and 32 intended rejections.
Missing controls are `decision-duplicate`, `decision-extra`, `decision-nonfinite`, `decision-underflow`, `kappa-Z-proof`, `kappa-omit-null`, `rho-proof-duplicate`, `rho-wrong-bounds`, `zero-empty-row`, `zero-raw-map`, `zero-scale-proof`.

The remaining eleven reports subsequently arrived. The
[complete archive](records/export-controls.json.xz) retains every
baseline, tested export, changed reference where applicable, report
and receipt. Its SHA-256 is
`7d1cc67fc79b99e60ab4b8f7666b09a6de79c88be9370fe2a2b6cba10cc1757d`.

<!-- replay: python3 export_records.py controls -->

All 34 accepted and 42 deliberately malformed exports gave the registered outcomes.

This closes the rejected-export schema controls. The failed attempts
inside successful retries still require their own guard. No compiled
physical fit has been compared with a reference here.

### Failed attempts inside successful fits

The [retry preflight](records/retry-preflight.json) began after all 76
schema controls finished. The [receipt audit](retry_records.py) checks
that ordering, the unchanged checker and the four original reference
hashes. The preflight receipt SHA-256 is
`2c3909b8262a812a176f69f870096480aad50b9d6a9ee05adccc082d97502c51`.
The two four-ring cases each have one unsuccessful attempt. Each
six-ring case has two. Check every failed attempt even if the last
attempt succeeds.

<!-- replay: python3 retry_records.py preflight -->

The retry preflight verified six failed attempts in four maps and 36 control names.

The [complete retry archive](records/retry-controls.json.xz) has SHA-256
`3f3dc8655e455484c2e5c68fe809d29c238883d55a6c38806042d788a86006e5`.
Two interrupted uploads resumed in their original workflows. One
interrupted download required a second request for the receipt. Each
case ran once.

<!-- replay: python3 retry_records.py controls -->

All six valid retry controls and 30 intended rejections gave their registered outcomes.

The two structural guards now cover the registered failed exports and
failed attempts in successful retries. This leaves the final map,
compiled path, reverse peers and numerical comparisons to check separately.
