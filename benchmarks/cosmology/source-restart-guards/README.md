# Recovery and rejection checks for distributed sources

All 53 registered Rust invocations passed on REANA on 30 December 2026.
The [protocol](PROTOCOL.md) covers accepted endpoints, including the
initial state before a draw. These tests use in-process peers. See the
[separate MPI experiment](../source-restart/README.md) for different
writer and reader processes and the [command-line runs](../source-driver-mpi/README.md)
for files produced by the user-facing solver.

| Source | Independent jobs | Coverage |
| --- | ---: | --- |
| `37b9d58ef` | 21 | Existing stars, holes, dark clocks and collective source tests |
| `73420a700` | 4 | G3 and active K08 with 2 → 3 → 2 → 1 owners, failed writes, inconsistent controls and damaged data |
| `0ce561daf` | 2 | Empty and partial writer ranges, including corruption outside a new reader's slice of a page |
| `4ae487bfd` | 26 | Repeat the 21 regressions and four recovery cases after enabling file-based MPI sources, plus one driver motion test |

The [two recovery sequences](../../../crates/galaxy-sim/tests/cosmic_source_restart.rs)
include empty gas owners. They match the saved material, gravity and
birth records after a rank change and the next step against uninterrupted
evolution. The sink becomes active before the second write and accretes
and heats after the restart. The refusal cases retain the original file.
The [page tests](../../../crates/galaxy-sim/src/cosmic/stars/checkpoint/divided/pages.rs)
check the complete page even when only some rows are needed.

## Reproduction

From the repository root, `python3 -B benchmarks/cosmology/source-restart-guards/verify.py`
checks the [receipts](receipts.json) against the test names, Linux binary
hashes, commands, requested resources and recorded output. Each build
used the locked release profile with LTO off and 16 codegen units. Use
`cargo test --locked --release --no-run --target x86_64-unknown-linux-gnu -p galaxy-sim`
with the matching `--test cosmic_NAME` or `--lib` for the two page checks.
Each REANA job ran a single named test with one CPU, 3 GiB and one
worker per numerical library. The initial creation of the sixth stellar
workflow returned an error. After checking both the base name and the
versioned name were absent, the same request produced the recorded
version 1. No test result was replaced.

This covers a shared file with all peers alive. It does not exercise
host loss, simultaneous independent writers or restart inside a substep.
