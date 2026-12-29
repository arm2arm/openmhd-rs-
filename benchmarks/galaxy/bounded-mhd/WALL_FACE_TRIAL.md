# A single contact on a measured boundary face

The [independent input review](WALL_FACE_INPUT_REVIEW.md) approved
the [packet](wall-face/README.md) at `79d63c45`. This trial is scoped to
that exact byte sequence. The Rust [integration test](../../../crates/mhd-vector-pot/tests/bounded_wall_face/main.rs)
transcribes the literal values and ordered actions with one test per row.
Its preflight must check the four file hashes, the 17 exact names and a
locked Linux release build. Compile with `cargo test --locked --release
--no-run -p mhd-vector-pot --test bounded_wall_face`. After implementation
review and matching preflight, use a separate REANA job per case, one
CPU and 2 GiB with all thread counts one and a 300 s timeout, invoking
the test executable with `--exact NAME --nocapture --test-threads=1`.
Capture all progress bytes, including any assertion failures.

[Binding](../../../crates/mhd-vector-pot/tests/bounded_wall_face/binding.rs)
resolves old and current handles on two real, separately built meshes.
[Trial](../../../crates/mhd-vector-pot/tests/bounded_wall_face/trial.rs)
uses the current face outside the oracle. It checks the current incidence
and stages one application of the returned lab flux, with an ordered
journal of paired gas and support entries. Publication checks the last
reaction, signed work, impulse, face torque, prefix, totals, applied set
and full state bytes. [Oracle](../../../crates/mhd-vector-pot/tests/bounded_wall_face/oracle.rs)
checks the analytic geometry, root, exact contact ceiling, integrals,
normal source, representation term and independent ledger values. Only
the disposable one-incidence budget is mutable. There is no physical
timestep, stage reconstruction, adaptation or B update.

## Interpreting the raw witnesses

A `WITNESS` line carries a label, SHA-256 and hex bytes. The trusted,
offered, successful request and returned preimages use the 555-byte layout
of the packet. A stale face handle cannot be resolved on the current
geometry. Retain its `HANDLES` row instead of an offered preimage.
`CARRIED` records the separately supplied digest. `OUTCOME` gives the
actual typed result with counts for solves, stages and publications.

The state images begin with the trusted preimage and its 32-byte digest,
five conserved integrals and the two tracer masses. Integers and binary64
values use little endian, including signed zeros. Each length is u64.
After the journal count, each entry has the 17-byte boundary key, three
epochs and slot, two ledgers (xyz impulse, xyz torque, work), a 32-byte
provenance digest and a length-prefixed receipt. The synthetic entry
has the static input digest and an empty receipt. The six patch pairs
and global pair follow the journal, then a count and the applied keys
with epochs and slot in sorted order.

The successful receipt starts with the returned preimage. It contains
the branch byte, root point, bracket, pressure endpoints, velocity bound,
two u16 iteration counts and a probe-presence byte (zero at contact).
Then come star density, pressure, velocity and field, traction, CFL,
both waves, both fluxes (mass, energy, cold, metal, momentum, induction),
lab and normal EMF, signed ledger pair, outward five-vector and two
tracer increments, then the centroid representation torque. The staged
image is captured before a possible late mutation. The altered image
changes only the support journal work, preserving the original receipt.
Use the full boundary images for byte comparisons. A duplicate after
publication must retain that publication, including all signed zeros.

## Results on 27 December 2026

**All 17 cases gave their registered outcomes.** The [implementation
review](WALL_FACE_REVIEW.md) allowed the run of `9fa1d9a2`. The preflight
`oc3-wfpre9fa1d9a-build.1` passed before the seventeen separate workflows
`oc3-wface9fa1d9a-CASE.1`. The [archive](records/wall-face.json.xz) keeps
every script, receipt and raw witness. Its SHA-256 is
`6ca0129094cc8181b925c7a8bc3660b000fb3d03174468a41fde00d7e298bc3d`.
The [replay](wall_face_report.py) decodes the state bytes itself and
compares them with the frozen packet in exact fractions.

<!-- replay: python3 wall_face_report.py -->

All 17 cases gave their registered outcomes: 1 accepted and 16 refused.
The 65 committed states match the opening budget or the one published exchange byte for byte.

The gas gained an x impulse of 111/256 and the wall support lost the same
amount, with matching torque and work. Repeating the exchange, before or
after publication, changed nothing. Flipping the sign of the support work
after staging was caught before any total changed.

A [second review](WALL_FACE_TRIAL_REVIEW.md) by Codex was committed on
28 December, after these runs. It states that it used only the source and
checksums, and it calls its outcomes predictions. It gives 1,693 bytes for the opening state, 3,032 after the
exchange, and a change of byte 1012 alone in `late_work`. The raw
witnesses match, and the replay now checks these numbers.

This covers one prescribed contact on one face of one cell. A fitted wall
field, moving stages, restart and the galaxy remain open.
