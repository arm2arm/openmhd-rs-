# Replaying the rank checks

Use the [registered cases](PROTOCOL.md), [equal-key supplement](TIES.md)
and [manifest](workflows.json). All executions belong on REANA. Each
case uses its own working directory. The downloaded files can be
inspected separately without launching MPI.

## Builds

Use the Rust 1.101.0, locked offline, Zig 0.14.1, Linux x86-64 glibc
2.28, 16 codegen units, release LTO off setup in [the serial
instructions](../REPLAY.md). Export each base with

```sh
git archive --format=tar.gz "$base" Cargo.toml Cargo.lock rust-toolchain.toml apps crates > src.tgz
mkdir "$dest"
tar xzf src.tgz -C "$dest"
```

| Build | Base | Sidecar source |
| --- | --- | --- |
| probe | 66c498447 | 03e3d117d |
| plain | 66c498447 | none |
| both | 66c498447 | 523db8f8f |
| direct | 523db8f8f | included |
| ties | 92994a00d | included |

Only for probe and both, run from the repository root with `side`
set to the sidecar source and `dest` set to the extracted tree.

```sh
f=crates/galaxy-sim/examples/cosmic-box.rs
for file in "$f" crates/galaxy-sim/src/cosmic/order.rs \
    crates/galaxy-sim/examples/cosmic_box/dark_ids.rs crates/galaxy-sim/tests/cosmic_ids.rs; do
    mkdir -p "$dest/$(dirname "$file")"
    git show "$side:$file" > "$dest/$file"
done
git show "f9f670a61:$f" > "$dest/ancestor"
git show "66c498447:$f" > "$dest/theirs"
git merge-file "$dest/$f" "$dest/ancestor" "$dest/theirs"
```

Require exit zero. The tree digest is the SHA-256 of
`find apps crates -type f | LC_ALL=C sort | xargs sha256sum` inside
the export, before compiling. The manifest also records the exact
driver and binary hashes. File paths and toolchain differences can
affect rebuilt binaries.

Use the hash-pinned PyPI wheel
`mpich-5.0.3-py3-none-manylinux_2_28_x86_64.whl`, extracted under
`mpich-5.0.3.data/data` (MPIROOT). For the rsmpi C shim, MPICC reports
`zig cc -I$MPIROOT/include -L$MPIROOT/lib -lmpi` on `-show`.
Otherwise use `zig cc -target x86_64-linux-gnu.2.28 -I"$MPIROOT/include"`,
removing cc-rs's competing `--target=x86_64-unknown-linux-gnu`.
Use `zig ar` and supply bindgen with the Linux target and Zig's
`lib/include` then `lib/libc/include/{x86_64-linux-gnu,generic-glibc,x86-linux-any,any-linux-any}`
as system headers, with `-nostdinc`. Build the world probe with this
MPICC, `-O2 -Wall -Wextra -Werror world.c -o world -L"$MPIROOT/lib" -lmpi`.

From each extracted tree, use Bash and set `example=cosmic-box-mpi`
except for `ties`, which uses `cosmic-ids-mpi`.

```sh
export CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16
args=(--locked --offline --target x86_64-unknown-linux-gnu)
mpi=(--manifest-path apps/openmhd-mpi/Cargo.toml --example "$example")
cargo fmt --all -- --check
cargo clippy "${args[@]}" "${mpi[@]}" -- -D warnings
cargo build --release "${args[@]}" "${mpi[@]}"
# Only direct and both
cargo clippy "${args[@]}" -p galaxy-sim --example cosmic-box --test cosmic_motion --all-features -- -D warnings
cargo build --release "${args[@]}" -p galaxy-sim --example cosmic-box
cargo test --no-run --release "${args[@]}" -p galaxy-sim --test cosmic_motion
```

The first shim build failed on the duplicate target argument. The
wrapper above fixes that without changing the source. Zig warned about
a deprecated linker optimization option.

## Staging on REANA

Use the image digest, argv, input SHA-256, resources and workflow names
in the manifest. Set RAYON_NUM_THREADS, OMP_NUM_THREADS, MKL_NUM_THREADS,
OPENBLAS_NUM_THREADS and RUST_TEST_THREADS to 1. Stage the indicated
binary as executable `solver`. For MPI jobs create `mpi.tar` under the
wheel's data root from the relative paths `bin/mpiexec`,
`bin/hydra_pmi_proxy`, `lib/libmpi.so.12` and all files under
`lib/mpich/`. Use sorted paths, no directory entries, Python
`tarfile.USTAR_FORMAT` with TarInfo defaults and mode 0755 for each
file. This retains the bundled runtime's relative layout.

* `world` and `probe` are the collective and original parser checks.
  `directmotion` and `bothmotion` execute the motion guard.
  All but `ties` and `wide-make` use [case.py](case.py). Check all input hashes before
  starting. The wrapper checks the MPI labels, exits, native and companion
  pairs and inventory. Exit 1 from an expected rejection is preserved in
  the log. It succeeds as a control only with the intended diagnostic
  and unchanged files.
* For `ties`, make `expected` from the six filename and digest pairs
  in the previously registered serial versus local-rank log, in printed
  order, as `digest  filename` with one LF per line. Use the recorded
  shell argv and require all three rank confirmations and six OK lines.
* Seed the other cases from [the archived input](../evidence/). Decompress
  the initial file, restart and motion marker. Include both corresponding
  sidecars only for tracked runs and the deliberate `drop` case. Omit
  restart.bin.ids for `missing`, XOR its last byte with 1 for `damage`.
  Use `gas-angled` plus LF as the marker for `angleread`, `angleon`,
  `angleoff`, `serial`, `plain` and their continuations. All others
  use the archived marker. This creates two manufactured starts with
  the same initial conditions before any evolution.
* After the no-step guards, run the step-64 cases concurrently and
  compare within each motion. For step 65 replace the restart pair
  with the outputs from `directon`, `oldon` or `angleon`, respectively,
  for both the serial and two-process jobs. Keep the same initial file
  and motion marker. Compare downloaded native and companion bytes
  against one another and the printed hashes. Use [the checked reader](../reader.py)
  on every tracked pair.

For the [wide-face series](WIDE.md) stage [wide.py](wide.py) in a
separate REANA workflow with the original four uncompressed initial
and step-63 native and companion files. Check its output hashes before
distributing them without the `wide-` prefix. Use the collapsing marker
for `wide-base` and `wide-collapse`, and the angled marker for
`wide-plain` and `wide-angle`. Only the latter of each pair gets the
two companions. Submit all four after the regular step-64 comparisons.
Uploads for regular `plain` and `wide-angle` each needed a missing
initial snapshot part supplied in the original created workflow before
launch. No duplicate workflow ran.

## Reading the evidence

Run `python3 -B benchmarks/cosmology/gas-box/arepo/history/ids/mpi/inspect_outputs.py`
from the repository root with NumPy installed. This unpacks one
representative of each motion and epoch in a temporary directory, checks
the compressed and raw hashes and calls the sidecar reader. Identical
native epochs and restarts are stored once. The manifest contains
the individual hashes from each workflow and the full reader audit of
tracked files.
