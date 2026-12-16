# Reopening mixed Lloyd steps on the closing ranks

The optional `--stencil-open` path reproduced the [owner-parent](OWNER_PARENT.md)
trajectory on one and two nodes. It removes the dedicated all-rank
exchange of the nine gas and magnetic evolution values at eligible
mixed reopenings. On the 8³ mesh every rank still needed all 512 magnetic
inputs. The total measured receive volume rose 12.06%. Keep the option
experimental. M3 remains open.

## What changes

The solver keeps the accepted native rows on the owners that closed
the last window. It also retains the auxiliary velocity deposit, bulk
velocity, stencil identities and a digest of the local gas and potential
subscriptions. The nonlocal auxiliary data add to storage. The native
row counts alone cannot measure peak memory.

1. Recover local gas velocities and sound speeds. Rank commitments bind
   them to the closing Peano–Hilbert cut and accepted geometry. Run the
   predictive Lloyd iterations on those owners.
2. Build the opening operators on the old cut. Exchange the gas, vector
   potential and cleaning scalar needed on each rank. Validate the ordered
   input against the digest formed at the preceding close. Compute the
   owner rates and distributed magnetic correction.
3. For the shared timestep limiter, send eight bytes per remote cell plus
   112 bytes per remote rank, including the parent, trial width and producer
   identity in the checks. Transfer derivatives, cell data and incident
   samples to the new owners. The accepted rollback rows stay on the
   previous cut.

The initial opening, common Heun fallback and ineligible methods still
use the full parent. The solver still builds a global state at closure.
It shares the geometry catalogue, mesh velocity map, diagnostic magnetic
field and clock bounds. The native checkpoint format and defaults are
unchanged.

## Gas comparisons on nnewl2

The [fixture](../../../../../../crates/mhd-vector-pot/examples/moving_bins/fixture.rs)
uses a periodic unit cube, binary64 code units, an ideal gas with
γ = 5/3, initial density and pressure of one and mean magnetic field
(0.125, −0.0625, 0.25). The sinusoidal perturbation of generator positions
has amplitude 0.108 cell widths. One predictive Lloyd iteration limits
the correction to 0.1 times the sound speed. Four fixed-incidence mixed
windows give 16 ticks, with three reopenings at ticks 5, 9 and 13.
The 4³ and 8³ cases end at 2⁻¹⁹ and 2⁻²³ respectively. The shorter
8³ interval tests the exchanges without claiming spatial convergence
or coverage of topology events.

Each job allocated four MPI ranks with two Rayon workers per rank on
eight distinct cores. The same executable ran the prior path first,
then the trial on the same cores. Times are seconds on the slowest
rank. Peak RSS is the maximum rank high-water mark in KiB. Each row
is a single pair. The small differences establish no speed advantage.

| Mesh | Nodes | Job | Prior s | Trial s | Prior peak KiB | Trial peak KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 4³ | 1 | 5553 | 12.165 | 12.257 | 185384 | 185392 |
| 4³ | 2 | 5555 | 12.209 | 12.395 | 189768 | 189996 |
| 8³ | 1 | 5554 | 142.132 | 142.883 | 265760 | 263260 |
| 8³ | 2 | 5556 | 142.791 | 142.981 | 269544 | 266608 |

| Mesh | Local rows by rank | Gas rows including ghosts | Potential rows per rank | Prior bytes | Trial bytes |
| --- | --- | --- | ---: | ---: | ---: |
| 4³ | 12, 12, 16, 24 | 64, 64, 64, 64 | 64 | 18,484,344 | 19,665,516 |
| 8³ | 96, 96, 128, 192 | 491, 474, 478, 497 | 512 | 165,571,072 | 185,532,604 |

Counts cover all 16 ticks across all four ranks. Agreement collectives
and network overhead are excluded. Both placements gave the same
counts. The [audit](stencil_open.py) checks the total difference against
the individual opening receives on each rank. All other ticks retain
their original traffic. The broad reconstruction stencils and additional
routing make the reduced clock block an unreliable predictor of total
communication. Measure a narrower exchange before expanding these runs.

## Evidence and limits

The [archive](../../../../../../tests/reference/m3_stencil_open/524fee0840/)
covers solver `524fee08407d6afa74efe5290f5227f9acd85c56`.
The first build tripped the workspace lint on the Lloyd interface.
The corrected typed input passed the workspace and MPI checks on REANA.
On nnewl2, job 5550 passed 223 MHD and 167 mesh tests.
Job 5552 moved 20 cells. All four ranks rejected a changed gas or
potential value, stale or swapped clock blocks and swapped velocity
commitments. Six corrupt closing deliveries also triggered rollback.
The retry matched serial.

All 17 REANA cases matched the earlier MPICH build on the physical
histories and four native payloads. These include restarting a two-rank
prefix on four ranks, uneven ownership on three ranks and a run on
eight ranks. The prescribed 8³ and 16³ waves use the existing route.
The 8³ irregular gas test above is a separate Slurm case. The paired
Slurm files matched byte for byte within each mesh, including both
placements. Comparisons across builds check fingerprints and SHA-256
seals separately.

**Cross-platform bitwise equality failed.** Job 5557 found that the
4³ nnewl2 checkpoint and the REANA checkpoint disagree at 310 of
11,214 comparable byte positions. The previous owner-parent build has
the same 310 differences, including each byte value on both sides.
Decoding the [cell records](../../../../../../crates/mhd-vector-pot/src/moving3/checkpoint.rs)
shows equal positions, windings and conserved gas values. Maximum absolute
differences are 4.17 × 10⁻¹⁷ in mesh velocity, 1.73 × 10⁻²² in vector
potential and 1.01 × 10⁻²⁸ in the cleaning scalar, rounded up.
The derived witness differs too. The cause remains unresolved.
The regression test requires equality within each platform and preserves
the exact difference sequence between platforms. No numerical tolerance
has been added.

## Reproduction

From the repository root with Python 3.12 and an MPI-enabled Rust
toolchain, use a fresh output directory and bind two cores per rank
for the timing runs. Use the same binary for both paths.

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_stencil_open.py -v
export CARGO_TARGET_DIR="$PWD/target/m3-stencil-open"
cargo build --manifest-path apps/openmhd-mpi/Cargo.toml --release --locked \
    --features large-geometry-budget --example moving-owners-mpi --example moving-face-faults
bin="$CARGO_TARGET_DIR/release/examples"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
run_gas() {
    output=$1
    side=$2
    shift 2
    mpiexec -n 4 "$bin/moving-owners-mpi" 2 --peers --sync-rows --compact-lloyd \
        --owner-proofs --local-lloyd --local-sweeps --incident-supports --owner-columns \
        --owner-lloyd --split-mean --split-gas --owner-rollback --lloyd-close --incident-close --replay-planes --owner-parent "$@" \
        irregular mixed new end "$output" assembly ${side:+"$side"}
}
result=$(mktemp -d)
run_gas "$result/prior4.bin" ""
run_gas "$result/trial4.bin" "" --stencil-open
cmp "$result/prior4.bin" "$result/trial4.bin"
run_gas "$result/prior8.bin" 8
run_gas "$result/trial8.bin" 8 --stencil-open
cmp "$result/prior8.bin" "$result/trial8.bin"
mpiexec -n 4 "$bin/moving-face-faults" direct stencil-open
```
