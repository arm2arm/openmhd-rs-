# A distributed black-hole gas source

[The protocol](PROTOCOL.md) tests one K08 sink on a fixed snapshot of a
periodic cosmological gas box. The source is opt-in. The cosmological
driver still owns potential selection, orbit integration, gravity refresh,
star creation and the interval clock. This control advances none of those.
It makes no measurement of strong scaling, full-box evolution, BH mergers,
magnetic fields or restart. Existing driver defaults and restrictions stay
in force.

## Measurements

**All 24 paired checkpoints matched by bits after the repair.** On
REANA the 4,096-cell serial job and MPICH jobs at 1, 2, 3 and 4 ranks
reproduced the sink fields, all gas hashes and the conservation residuals
at each of six endpoints. The largest scaled residual was 1.90 × 10⁻¹⁴,
below the 2 × 10⁻¹¹ limit. This tests partition invariance of the source.
The two implementations share the physical transfer equations.

The [initial run](first.json) passed all eight unit controls but failed
the bitwise sink check at seeding for every rank count. The [sign
investigation](ZERO.md) records why the serial aperture gave −0 and
the first integer sum gave +0. The gas digests agreed throughout.
The repaired source preserves the sign in the same collective.

The [repeated matrix](evidence.json) uses source `cb757d09a`. Values
below are from the independent serial job. Intervals use 10¹³ physical
seconds, except the last forced limit probe (10⁴⁴ s). The scale factors
are prescribed inputs to individual source calls. The final interval
deliberately violates the normal step limit to stress the debit cap.

| a | Endpoint | Host mass | Sink mass added | Heat | Largest gas mass loss | Max scaled residual |
|---:|:---|---:|---:|---:|---:|---:|
| 0.095 | Before assembly | 0 | 0 | 0 | 0 | 0 |
| 0.100 | Seed | 0 | 0.002 | 0 | 21.4914% | 1.48 × 10⁻¹⁶ |
| 0.101 | Frozen | 0.6 | 0 | 0 | 0 | 0 |
| 0.102 | Latch | 1.2 | 0 | 0 | 0 | 0 |
| 0.103 | Eddington-limited | 1.2 | 1.4068263 × 10⁻⁵ | 6,321.9621 | 0.18495% | 1.90 × 10⁻¹⁴ |
| 0.104 | Forced debit cap | 1.2 | 0.0037975336 | 1,706,526.50 | 50% | 1.87 × 10⁻¹⁴ |

Mass is in 10¹⁰ M☉/h and heat in those units times (km/s)². Residuals
cover total mass, metals, all three momentum components and scaled
energy, using the [registered normalization](PROTOCOL.md). The first
active interval sampled Bondi and Eddington rates of 5.877 × 10²⁵ and
4.126 × 10²² kg/s. The gas retained all deferred gravitational work.

In the 16³ box the sink sits at (0, 0.5, 0) comoving Mpc/h with h = 0.678.
The 5 physical kpc/h host aperture excludes the first star. Two further
stars at x = 0.99 and 0.01 cross the threshold. On the regular mesh the
outer eight selected centroids tie with the enclosing 41st. Their cubic
weights are too small to produce a representable mass debit. The other
32 donors span two distinct owners in each multi-rank box. Each owner
at four ranks holds 1,024 cells and 512 copies. The three-rank partition
uses 1,024, 1,024 and 2,048 owned cells.

## Caller contract

Create a replicated `K08::for_box(config, start, width, dark_count, gas_count)`
using the *global* counts. On each accepted source interval, every peer
calls the following inside its current peers scope.

```rust
let changed = model.advance_divided(
    &mut gas, &local_stars, units, a, seconds, seed_site,
)?;
```

Supply one occurrence of each live star across all ranks. Any unique
ownership rule works. The fixture distributes stars cyclically by birth
ordinal. The source neither exchanges star IDs nor checks their global
uniqueness. Supply the same scale factor, duration in physical seconds,
unit conversion, sink state and optional potential minimum on all ranks.
When `changed` is true the caller must refresh gravity. Inspect
`model.hole.active_since` separately. The host can cross the activation
threshold in an interval without transferring mass. The serial comparison
uses `K08::advance` on an undivided box.

The [K08 equations and units](../../../../docs/galaxy/COSMIC_BLACK_HOLE.md)
apply, including the printed sound-speed law, the common donor cap,
Bondi/Eddington minimum and feedback on the *actual* transfer. The
serial and divided paths share the ordered sample and transfer code.
Distributed writes are staged until the entire donor set, sink and budget
pass. Only a selected global cell's owner supplies its state. Every local
copy installs the same final state. A separate refresh checks this by bits
in the benchmark.

## What crosses ranks

* Each owner scans its own centroids and keeps a heap of 41 distance and
  global-index pairs. Exact ties favour the smaller global index. A binary
  tree sends 82 binary64 values per edge, including padding. There are
  P − 1 sends in at most ⌈log₂ P⌉ rounds. A single-writer integer reduction
  returns the ordered 41 keys. The exchange API uses O(P) local slots for
  routing, including empty messages.
* Forty rows, each 11 integer words, carry the owner count, cell volume
  and all nine conserved fields through an MPI sum. One nonzero writer
  preserves floating-point bits. Every rank evaluates these 40 rows in
  the serial order. No peer receives a full gas box.
* Inside the aperture, positive binary64 stellar masses accumulate as
  integers in units of 2⁻¹⁰⁷⁴. A single 69-word sum combines 68 base-2³²
  digits and an explicit-zero flag. The result rounds once, nearest with
  ties to even. This is independent of rank count, including empty ranks.
  For arbitrary masses the serial sequential sum can differ in the last
  bits, which could change a threshold decision. The registered stellar
  populations give the same rounded sum. No star catalogue is replicated.
* Small additional consistency reductions cover shared inputs and invalid
  local data before ranks can take different control paths. The four
  1024-cell block digests and sums used for measurement and the independent
  ghost refresh belong to the benchmark alone.

## Evidence and reproduction

Run `python3 -B benchmarks/cosmology/k08/mpi/verify.py` from the repository
root to check both sets of receipts offline. The verifier checks 26
unique workflow names, hashes, process counts and all measured fields.
It requires the original four failed sink comparisons and an unchanged
serial result. The revised jobs use `om26-bh30cb757d09-*.1` for preflight
and `om26-bhmp30cb757d09p{0,1,2,3,4}-box.1` for the live matrix, where
p0 is serial. An interrupted p2 upload left its workflow in created state.
The three compressed binary parts were downloaded and verified, the
missing launch script restored and checked, and that same workflow started
once. The [preparer](prepare.py) reproduced all 49 staged files exactly.

Workspace formatting and Clippy on all targets and features passed.
Strict Clippy passed for the galaxy-sim package and staged MPI example.
The linker ignored a deprecated optimization option. Only the eight
targeted library controls and five source workflows ran per matrix.
The complete workspace test suite has not been run.

The [driver](k08-gas-mpi.rs) lives here so it adds no binary or feature to
the application. The following commands build Linux artifacts only. Use
Rust 1.101.0, installed locked dependencies and the x86-64 Linux toolchain.
The recorded cross-build used Zig 0.14.1 targeting glibc 2.28, MPICH 5.0.3
and the wheel's headers and shared libraries. A native Linux build can
produce different executable hashes. Point `MPIROOT` at the Linux MPICH
wheel's extracted `mpich-5.0.3.data/data`, with MPICC and the compiler
configured to use this MPI.

```sh
d=benchmarks/cosmology/k08/mpi
out="$PWD/results/k08-replay"
mkdir -p "$out/src"
git archive cb757d09a Cargo.toml Cargo.lock rust-toolchain.toml apps crates "$d" |
  tar xf - -C "$out/src"
export CARGO_TARGET_DIR="$out/target"
export CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16
(
  cd "$out/src"
  cp "$d/k08-gas-mpi.rs" apps/openmhd-mpi/examples/
  cargo test --no-run --locked --release --target x86_64-unknown-linux-gnu \
    -p galaxy-sim --lib --message-format json > "$out/build.json"
  cargo build --locked --release --target x86_64-unknown-linux-gnu \
    --manifest-path apps/openmhd-mpi/Cargo.toml --example k08-gas-mpi
)
unit=$(python3 -c 'import json,sys; print(next(m["executable"] for m in map(json.loads,sys.stdin) if m.get("executable")))' < "$out/build.json")
python3 -B "$d/prepare.py" "$unit" "$out/preflight"
```

Submit all eight prepared folders as **independent concurrent REANA jobs**,
each with a fresh name and caching disabled. From each folder use
`reana-client run -w "$unique_name" -o CACHE=off` with the configured
client. Wait for finished status, verify both downloaded outputs against
the receipt, and require exactly one named passing test per case.
Then prepare and submit the five new live jobs the same way.

```sh
python3 -B "$d/prepare.py" \
  "$CARGO_TARGET_DIR/x86_64-unknown-linux-gnu/release/examples/k08-gas-mpi" \
  "$out/live" --mpich "$MPIROOT"
```

Each job requests one CPU per MPI rank, 4 GiB total, and one Rayon,
OpenMP and BLAS thread per process. The serial job also stages the MPI
runtime because it uses the same linked executable. The cluster receipts
say `nproc=1` under these thread settings and `cpu.max=max 100000`. Rank
and PID logs confirm distinct processes within a single job. Physical
core placement is unverified.
