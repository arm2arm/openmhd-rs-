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
