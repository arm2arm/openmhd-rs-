# Collective checks for the expanding box

All eleven [registered cases](PROTOCOL.md) passed on REANA at `1ed0ba47f`
on 30 December 2026. Both four-rank runs reproduced every archived
`BOX` and `HOLE` line from the [live K08 control](../live-k08-mpi/README.md)
byte for byte. The clean and repaired runs each ended with 4,981 stars
and one gas-funded seed at a = 0.0100003.

| Test | Result |
| --- | --- |
| [Two-peer setup and stepping](../../../crates/galaxy-sim/tests/cosmic_collective.rs) | A different mesh at construction, each of eight mismatched accuracy controls during evolution, and disagreement about which clock to call were rejected on both peers. Shared and bin-zero retries succeeded. |
| [Two-peer force return](../../../crates/galaxy-sim/src/cosmic/returns.rs) | One malformed table or failed field rejected the solve on both peers before the hole force broadcast. Valid out-of-order rows and an empty owner passed. |
| Source-free divided box | One, two, three and five in-process peers reproduced the single-process state after four steps including a sort. |
| Dark block clocks | The three existing controls passed, including 144 pair kicks over eight fine intervals. The serial active K08 bin-zero and rejection control passed. |
| MPI | Four box records and three black-hole records matched in each of the two runs. Process IDs and timings were excluded from the comparison. |

The shared and block clock entry points compare a fixed-size signature of
their controls through `peers::alike` before advancing. TreePM force owners
check global IDs, their exact local catalogue slots, complete finite
accelerations and the existing allowed work range. The existing final vote
now requires one valid row per slot on every rank. Each owner keeps its own
rows. No global collection of the field was added.

## Reproduction and limits

The [receipts](receipts.json) include the resource requests, commands,
image and solver digests, workflow IDs and complete measured output.
Recheck them from the repository root with
`python3 -B benchmarks/cosmology/gravity-guards/compare.py`.

Build for Linux x86-64 as in the
[stellar control](../stellar-mpi/README.md#reproduction), including its
release profile, MPICH runtime and single-thread settings. Build the Rust
harnesses with `cargo test --locked --release --no-run -p galaxy-sim --lib
--test cosmic --test cosmic_blocks --test cosmic_collective --test cosmic_holes`.
Stage the matching harness as `solver` in each independent REANA job.
The two MPI jobs use the [live wrapper](../live-k08-mpi/case.py) and the
`cosmic-stars-mpi` example. Run the exact commands in the receipts.

Malformed messages were injected into the in-process receiver. The MPI
runs exercised clean evolution and rejected inconsistent user inputs.
Recovery from process loss or transport failure was outside the test.
The MPI containers each reported one available processor despite the
four-CPU request. These are small correctness controls with no scaling
claim. The complete workspace test suite was not run.

## Dark drift returns

The [follow-up protocol](DRIFT.md) covers the separate eight-word messages
that restore dark particles to their owners. Both receiver tests and all
three live mixed-clock replays passed in five further REANA workflows on
30 December 2026. A malformed message on one in-process peer caused both
peers to reject before the closing kick. An empty owner rejected an
unexpected particle. Both tests then reconstructed the valid catalogue.

In `mixed1`, `mixed4` and `retry4` all 30 BOX, BINS and HOLE records matched
the corresponding runs at `9503c795d` byte for byte. Each of the three
outer steps used four fine intervals, with 3,072 dark particles in bin 1
and 1,024 in bin 2. At a = 0.010102 each run had 1,672 stars and an active
sink after two accretion and heating steps. REANA uploads stopped early
for one unit control and `retry4`. Both original workflows started after
the missing inputs were uploaded and verified.

The [receipts](drift.json) describe a build of `9503c795d` with only
`crates/galaxy-sim/src/cosmic/block_clock.rs` taken from `8b0ab6f38`.
All 790 staged files, including the wrapper, matched `75bcbf332` byte
for byte. The manifest digest covers the sorted relative
paths listed under `source.paths`, each line containing the SHA-256,
two spaces, the relative path and a newline. At that integrated revision,
use the same release profile as above and the unmodified active clock
driver and wrapper. Each receiver test ran in the library harness. Each
MPI job requested 8 GiB and one CPU per rank, with one worker per rank.

Recompute the comparison with
`python3 -B benchmarks/cosmology/gravity-guards/compare_drift.py`.
The script checks every completion marker before removing it from the
output. It expects the earlier `active-k08-clocks/repeat.json` next to
this benchmark or accepts its path as the first argument.
