# Reproduce the moving magnetic work comparison

Use the [source protocol](PROTOCOL.md) and [particle analysis](POINTS.md).
The [native controls](controls.json) identify solver revision
`6ac1e216575dd3174d2891f28ef449a478d4fac3`, test and example binaries,
workflows, inputs, execution limits, output hashes, receipt text and
control logs. The original source is [3a8edee14](../rows/provenance.json).
The [reader](reader.json), [long force](point-controls.json) and
[source split](source-controls.json) controls also record their
individual script hashes. Each [first release](rows/reference.json)
and [physical comparison](rows/compare.json) points to one complete
lossless xz-compressed stdout per case. The four-step jobs checkpoint,
resume and compare in memory. The archives contain native rows and
checkpoint digests. They do not contain the binary checkpoint images.

## Replay the archive

From this directory use Python 3.12.13 and NumPy 2.6.0, with single
threading. Replaying only the main ledger uses the standard library.
The optional force decompositions use NumPy FFTs. Different numerical
libraries can change the last bits of reduced values. Native digests
and source identities are exact.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export VECLIB_MAXIMUM_THREADS=1
shasum -a 256 -c SHA256SUMS
python3 -B verify.py
python3 -B measure.py reference | cmp - reference.json
python3 -B measure.py compare | cmp - comparison.json
python3 -B points.py | cmp - points.json
python3 -B sources.py | cmp - sources.json
python3 -B figure.py | cmp - work.svg
```

[verify.py](verify.py) checks job counts and identities, the input
hashes for both reader generations, the solver digest, limits and
lossless histories. The main reader checks actual field and thermodynamic
states after closing impulses. It removes the independently established
nonkinetic contribution only when passing a copy to the earlier kinetic
source checks. It also checks the actual energy changes per owner and
the untouched global defect. The projection from induction flux to the
magnetic field stays observable.

[historical.py](historical.py) is an optional additional comparison using
the twelve original plain-text files named by the [parent manifest](../rows/provenance.json).
Those files were available for this comparison and are ignored by Git.
With that archive available, run

```sh
python3 -B historical.py /path/to/original/rows | cmp - historical.json
```

The [stored comparison](historical.json) records the parent output
hashes and the hashes of all numerical records with only the executable-
bound state and restart digests, elapsed time and peak RSS omitted.
All four new kinetic histories are verified against those numerical
hashes as part of the ordinary replay. The full [original summary](../through-d.json)
provides the original state diagnostics and restart hashes.

## Build and launch new workflows

From the repository root at solver revision `6ac1e2165`, use a locked
offline x86_64 Linux Rust toolchain with the project's MPI dependencies.
The recorded build cross-compiled from aarch64 macOS using Rust and
Cargo 1.101.0, LLVM 23.1.8 and the Linux MPICH 5.0.3 toolchain. The
linker warned that it ignored a deprecated optimization setting of 1.
Formatting and strict Clippy passed for the checks below. The full
workspace test suite was outside this run.

```sh
export CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16
cargo fmt --all -- --check
cargo clippy --locked --offline --target x86_64-unknown-linux-gnu -p cosmology -p mhd-vector-pot --all-features --all-targets -- -D warnings
cargo build --locked --offline --target x86_64-unknown-linux-gnu -p cosmology --release --example volume-expansion
cargo test --locked --offline --target x86_64-unknown-linux-gnu -p cosmology --release --example volume-expansion --lib --no-run --message-format json
```

Stage each target as `solver` and use the exact argument vectors and
container digest in the receipts. Use one independent REANA workflow
per command. Submit all ready peers concurrently. Set
`RAYON_NUM_THREADS`, `RUST_TEST_THREADS`, `OMP_NUM_THREADS`,
`OPENBLAS_NUM_THREADS` and `MKL_NUM_THREADS` to 1.
The binary controls run on one CPU and 2 GiB with a 240 s timeout.
Each Python method runs separately with the listed files in a single
directory on one CPU and 1 GiB. Keep numerical tests and evolutions
on REANA. Do not start a later release before its prerequisites pass.
Some first uploads stalled or returned HTTP 400. Only the missing
parts were restaged on those still-created jobs. All verified names
are first-run workflows with a successful exit receipt.

[cases.py](cases.py) gives the complete trajectory matrix. A representative
four-step command inside a 2 GiB, single-CPU job is

```sh
timeout 900 ./solver magnetic expanding axes guide 4 --volume-work
```

The original four arguments select kinetic work. The additional flag
selects the moving-volume source. The `axes` seed is a separate expanding
guide control. Its checkpoint identity differs from the original offset
seed. No ordinary command or physics default changes.
