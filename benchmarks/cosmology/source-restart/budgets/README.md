# MPI stellar budgets across a change of gas owners

The 16³ dense gas test now produces **identical checkpoint bytes** after
a two-to-three-rank restart and an uninterrupted three-rank run. Both
source rows and both black-hole rows match byte for byte. All 8,192
stellar births agree in global ID order. The gas, dark matter and stellar
row hashes, black-hole records and ordered births also agree with the
[earlier driver](../../source-driver-mpi/README.md) at all three saved
endpoints. That driver's checkpoint bytes differed between layouts.
Its maximum relative source difference was 2.493 × 10⁻¹⁴. Here it is zero.

[Protocol](PROTOCOL.md) · [Measured results and previous differences](results.json) ·
[Rust controls](evidence/controls.json) · [MPICH jobs](evidence/receipts.json)

| Cumulative cooling in box energy units | At a = 0.0101 | At a = 0.010101 |
| --- | ---: | ---: |
| Previous direct | 21457743.021456197 | 21488586.91831684 |
| Previous restart | 21457743.021456134 | 21488586.918316778 |
| [Direct](evidence/direct3.xz) | 21457743.021456115 | 21488586.918316755 |
| [Two-rank prefix](evidence/seed2.xz) and [restart](evidence/resume3.xz) | 21457743.021456115 | 21488586.918316755 |

The two new histories give cumulative scaled thermal work of
−1873.8715143943557 and −1873.8764513763124 at these epochs. The
largest relative errors in the inventory checks were 5.28 × 10⁻¹⁴ for
baryons and 6.05 × 10⁻¹⁴ for metals. The existing limit is 10⁻¹¹.
The periodic 50 comoving Mpc/h cube starts at a = 0.01 with 4,096
moving cells and 4,096 dark particles. Its dense zero-UV gas and
tiny target mass exercise stellar births, gas-funded K08 seeding and
black-hole heat. A box energy unit is 10¹⁰ M☉/h × (km/s)².

## Arithmetic and cost

Each previous owner summed its own sequence of binary64 terms. Moving
the boundary between 1,024-cell blocks changed the first rounding
before ranks combined their totals. In the divided solver
[each cell](../../../../crates/galaxy-sim/src/cosmic/stars.rs)
now contributes directly to 14 signed sums for the masses, metals,
thermal and kinetic transfers and three stellar momentum components.
A single integer collective combines the
[exact sums](../../../../crates/galaxy-sim/src/cosmic/stars/sum.rs).
Each field rounds to binary64 once per step, nearest with ties to even.
Duration, cumulative addition over steps, and the formula for scaled
thermal work are unchanged. The serial solver retains its original
addition order. Eligibility, draws, cell updates, ID assignment, and
checkpoint format stay the same.

Each sum uses 68 base-2³² digits in units of 2⁻¹⁰⁷⁴. This covers the top
binary64 bit at position 2097 and a 64-bit count. An owner sends digits
of magnitude below 2³², so each signed 64-bit collective sum and carry
fits through 2³¹ − 1 ranks. The collective takes 952 words (7,616 bytes)
of input per rank, independent of cell count. The existing
[birth prefix exchange](../../../../crates/galaxy-sim/src/cosmic/stars/stellar_mpi.rs)
now distributes one count per rank in place of its previous 15 fields.
This adds a collective and arithmetic per cell. Scaling is unmeasured.

## Scope of the evidence

All twelve REANA controls passed before the three MPICH jobs. The
controls include signed cancellation through oversized partial sums,
subnormal differences, ties and sticky bits, empty owners, half-ULP
terms at cells 1023 and 1024, invalid inputs, overflow and rejection
before a trial becomes live. They also cover the prior host-mass
reduction, source threads, thermal gas and owner changes with K08.

The two final checkpoints have the same three writers. Different final
writer counts can change page layout. Timing and sample counts in
`history.tsv` differ. Birth rows are distributed among writer files,
so the comparison orders the rows by ID. The dark clock used only
its coarsest bin. A previous checkpoint retains any earlier rounding
error in its cumulative totals. This comparison leaves the earlier
64³ z = 1 difference and failed z = 4 runs on record. It contains no
64³ evolution, wind campaign or cosmological qualification.

## Replay

From the repository root with Python 3.10 or later, verify the archived
bytes and reduce the receipts without evolving any cells.

```sh
cd benchmarks/cosmology/source-restart/budgets
shasum -a 256 -c SHA256SUMS
python3 -B check.py | cmp - results.json
```

The [reader](check.py) uses the existing
[checkpoint decoder](../../source-driver-mpi/checkpoint.py) to verify
all header and page digests, source totals and physical records. It
also reads the three previous archives and verifies the previous
cooling differences against their source rows.

The [protocol](PROTOCOL.md) was committed at `f60a55971`. Build source
`6ac404a03` with Rust 1.101.0, MPICH 5.0.3 and the Linux x86-64 target.

```sh
export CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16
cargo test --locked --offline --target x86_64-unknown-linux-gnu -p galaxy-sim \
  --release --test cosmic_source_restart --test cosmic_stars --lib --no-run
cargo build --locked --offline --target x86_64-unknown-linux-gnu --release \
  --manifest-path apps/openmhd-mpi/Cargo.toml --example cosmic-box-mpi
```

Stage each Rust test executable as `solver` in its own REANA workflow
with the arguments in `controls.json`. The five `cosmic::stars::` tests
use the library. Cases `atomic`, `direct` and `hole` use
`cosmic_source_restart`. The others use `cosmic_stars`. Use one thread
and 2 GiB per control with the recorded CPU requests.

For the three driver jobs stage `cosmic-box-mpi` as `solver`, MPICH
`bin/` and `lib/` in `mpi.tar`, and the unchanged
[case.py](../../source-driver-mpi/case.py). Use one CPU per rank, 4 GiB
per job and one thread per rank. Run `python3 -B case.py direct3` and
`python3 -B case.py seed2` concurrently. Supply the verified seed's
`next.xz` as `previous.xz` to `python3 -B case.py resume3`. The containers
reported one processor with the one-thread settings. Distinct process
IDs are recorded for all MPI ranks.

Formatting and strict Clippy passed for `galaxy-sim` and the MPI example.
The linker reported an ignored deprecated optimization setting. The
full workspace test suite was outside this comparison.
