# Collective rejection of inconsistent cosmological controls and force rows

Registered on 30 December 2026 at `dea1d7b12`. Retain the mass models,
time integrators, row ordering and successful arithmetic. Check that bad
input on one rank yields a collective error before any other rank enters
the next operation.

* Use two in-process peers to check construction and advance of the 4³
  dense expanding box. Change a single control on one peer. Cover the
  source-free, thermal stellar and live K08 paths, ordinary and dark block
  steps, plus a disagreement about which clock to call. Reject mismatches
  before the first kick, preserving state and allowing a common retry.
* Inject a malformed return into a synthetic two-peer TreePM force table
  spanning gas, dark matter, stars and one central hole. Include truncated
  rows, missing or repeated IDs, cross-owner and out-of-range IDs, invalid
  numeric IDs, nonfinite accelerations and invalid work estimates. Require
  rejection on both peers. Require valid rows in any sender order to
  reconstruct the exact canonical order including an empty owner.
* Rerun the existing source-free divided-box agreement test, dark clock
  controls and serial K08 bin-zero/rejection control. Replay the existing
  [live K08](../live-k08-mpi/PROTOCOL.md) distributed four-rank run and
  four-rank rejection case. Require the complete BOX and HOLE endpoint
  records to repeat the previous verified outputs exactly.

Execute each independent case in its own concurrent REANA workflow.
Request one CPU and 3 GiB per Rust test, four CPUs and 4 GiB per MPI job,
one test thread and one Rayon and numerical library thread per process.
These controls address failure handling and regression only.
