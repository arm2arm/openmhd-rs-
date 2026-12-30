# A periodic seed site from a distributed gravity solve

Every queried position matched the ordinary single-process K08 minimum
bit for bit. This held at all three endpoints with 1, 2 and 4 MPICH ranks
on the [dense G3 lattice](../stellar-mpi/README.md). The gas, dark
particles, stars, births and acceleration fingerprints matched at every
endpoint. Each layout also reproduced its own earlier control without
the query.

| Scale factor | Stars | x | y | z |
|---:|---:|---:|---:|---:|
| 0.0100001 | 1,662 | 0.890625070 | 0.015624970 | 0.015625020 |
| 0.0100002 | 3,324 | 0.890625140 | 0.890624940 | 0.953125040 |
| 0.0100003 | 4,983 | 0.140625210 | 0.953124910 | 0.015625060 |

Coordinates are comoving Mpc/h on a periodic cube of side 1 Mpc/h.
Every row is a new search around the last dark particle. The aperture
is 2 physical kpc/h. These are separate candidate locations, with no
accretion or orbit in this comparison. The lattice has no resolved halo.
The first minimum crosses a periodic seam relative to the anchor.

## What was checked

The [protocol](PROTOCOL.md) lists the separate REANA cases. Four controls
passed, followed by four box runs. The [long-range calculation](../../../crates/cosmology/src/mesh/slabs/binding.rs)
adds a scalar inverse transform only on request. With either CIC or TSC
it agrees with the serial point potential, including subtraction of the
full assignment self term and the zero Fourier mode convention. The
ordinary force and scalar energy control passed again.

The [query](../../../crates/galaxy-sim/src/cosmic/seed.rs) joins the
short potentials by global name to slices of the mesh potentials.
Each rank finds the deepest candidate inside the nearest-image radius.
A reduction selects the minimum, resolving exact ties by global name.
Only the anchor and winner positions are broadcast. No rank needs the
complete particle catalogue. A missing, extra or nonfinite row causes
collective rejection. The synthetic checks include empty owners and
ties at signed zero. The live solver rejects premature queries and, with
multiple ranks, a rank-dependent dark index.

The [results](results.json) retain the positions in decimal and binary64,
including the comparison of the global sums. One divided rank reproduced
those sums exactly. With two and four ranks the sums differed from serial
by up to 2.94 × 10⁻¹⁴ for source budgets and 5.33 × 10⁻¹⁴ for energy.
Both are inside the registered 10⁻¹¹ G3 limit. The strict comparison of
all sums for exact equality fails for these two layouts. The requested
CPUs match the rank counts, while the containers reported one available
processor. The experiment measures layout agreement only.

## Replay

From the repository root with Python 3.10 or later, verify the [receipts](evidence/receipts.json),
wrapper, binary digests, original G3 endpoints and the minimum at each step.

```sh
d=benchmarks/cosmology/seed-mpi
python3 -B "$d/replay.py" | cmp - "$d/results.json"
```

For new executions use the source in each receipt. Build `cosmology`
and `galaxy-sim` unit binaries with `cargo test --release --no-run --locked
-p PACKAGE --lib`. Build the box with the following command and stage the
result as `solver` with [case.py](case.py) and the MPICH 5.0.3 runtime.

```sh
cargo build --locked --release --manifest-path apps/openmhd-mpi/Cargo.toml \
    --example cosmic-stars-mpi
```

The measured Linux x86-64 build used Rust 1.101.0, LTO disabled and
16 release codegen units. Use [REANA](../../../docs/REANA.md) for all
executions. The arguments in the receipts invoke each independent case
separately. The driver uses `--seed-probe` and one Rayon worker per rank.
Keep harness and numerical library threads at one. Store reruns separately.
