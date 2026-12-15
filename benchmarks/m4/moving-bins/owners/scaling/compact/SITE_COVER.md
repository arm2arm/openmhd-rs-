# Which generator coordinates must a rank import?

On a periodic 64³ Cartesian product with eight Peano–Hilbert ranks the
largest candidate set contained **46,656 of 262,144 sites**. All face
endpoints and every generator that supported a vertex were present.
On 8³ the conservative search still selected every site.

This is a static discovery check. It covers the input to Voronoi
clipping. The comparison executable holds the full fixture outside the
timed call for validation. The moving MHD driver still uses its existing
site catalogue. No gas, dark matter or magnetic field was evolved.

## Bound and communication

[Discovery](../../../../../../crates/moving-mesh/src/three_d/oracle/indexed/discovery.rs) takes a periodic domain,
an epoch, an ordered directory of stable IDs and owners, and only the
calling rank's positions and winding labels. Each rank maps its local
sites to dyadic bins. Start with the largest power of two bins per
axis whose cube does not exceed the site count. Halve the resolution
if a bin is empty. The Cartesian products and jittered inputs here
all passed on the first round.

Let D² be the squared diagonal of one bin. For each site calculate
the squared distance to its farthest bin corner using exact dyadics.
Round up to a multiple of D²/256 by exact comparison. Pack the bin
ordinal and the resulting integer minus one into four bytes. Pick the
smallest such bound per bin and take the maximum R² over all bins.
Every point in the box has a generator within R. A point of a true
Voronoi cell must therefore be within R of its own generator. A second
generator whose bisector touches the cell has separation at most 2R.

Use the original [periodic offset enumeration](../../../../../../crates/moving-mesh/src/three_d/oracle/indexed.rs)
to retain bins whose squared gap is at most 4R². Include equality and
reduce addresses periodically. This keeps edge and corner contacts.
By symmetry, each source can construct its outgoing list from its
own occupied bins and the directory. Send a real generator at most
once to each interested peer. Restore the original global order after
checking epoch, endpoints, ordered keys, checksum, coordinate range,
bin and witness. All ranks participate in error agreement, including
ranks without generators. The directory remains global and costs
linear space in the system size.

## Measurements on two nodes

The [driver](../../../../../../apps/openmhd-mpi/examples/site-cover.rs)
uses a periodic unit cube, binary64 coordinates and signed integer
windings. The [irregular generator](../../../../../../apps/openmhd-mpi/examples/geometry/fixture.rs)
displaces the cell centres by up to one sixteenth of the spacing.
After discovery the existing supported builder uses the full input
to identify the owned generators, incident face endpoints and bisectors
at each polygon vertex. Every required site must occur in the candidate
set. Every returned position must match the source bits. A contact
counts each occurrence of a bisector at a vertex on an incident rank.

| Input | Ranks | Largest required set | Largest candidate set | Global sites | Counted receive bytes | Full coordinate bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Irregular 8³ | 8 | 201 | 512 | 512 | 232,568 | 172,032 |
| Irregular 16³ | 4 | 1,585 | 2,304 | 4,096 | 339,628 | 589,824 |
| Irregular 16³ | 8 | 977 | 1,728 | 4,096 | 676,984 | 1,376,256 |
| Product 16³ | 8 | 1,000 | 1,728 | 4,096 | 676,984 | 1,376,256 |
| Product 32³ | 8 | 5,832 | 8,000 | 32,768 | 2,684,024 | 11,010,048 |
| Product 64³ | 8 | 39,304 | 46,656 | 262,144 | 13,579,384 | 88,080,384 |

Use the sum of MPI application receive counters. Each directory round
charges 185 bytes per remote rank plus four per remote site. The
direct phase charges eight bytes per remote rank, 120 per nonempty
peer packet and 56 per imported site. The counters exclude agreement
hashes and MPI protocol overhead. The comparison column is calculated
as 48 bytes for three positions and three winding integers times the
site count times the number of remote ranks. This is a hypothetical
full broadcast with no framing. It does not measure a second transport.

On 64³ the candidate check covered 22,708,224 vertex-plane occurrences.
The counted payload was 84.58% smaller than the full coordinate estimate.
On the eight-rank 8³ irregular case it was 35.19% larger. The 64³ run
used one Rayon worker per rank. Elapsed times include collective waits
while sharing the cluster. These measurements establish coverage and
payload only.

## Replay

The solver was `57d6f208fdaba493ea6103c19289dbc82def6e46`. Job 4678
passed 149 mesh tests. Jobs 4679–4689 used runner
`249ac976108a711b01934e9579bd5277e224bee2` for the
[pilot](../../../../../../tests/reference/m3_site_cover/57d6f208fd/pilot.json).
Jobs 4690–4701 used `e9b3ee472b722b54b1040ea08cfff4ac6c82b955`
for the [expanded matrix](../../../../../../tests/reference/m3_site_cover/57d6f208fd/matrix.json).
Job 4702 reread all 23 raw records. All eleven repeated inventories
and byte counts agreed. Job 4715 checked the archives and corruption
controls. Run the portable review at the repository root with

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_site_cover.py -v
```

For fresh runs build the MPI example with the large geometry budget.
Run with one worker per rank on two nodes for the 64³ comparison.

```sh
cargo build --manifest-path apps/openmhd-mpi/Cargo.toml --release --locked \
  --features large-geometry-budget --example site-cover
srun --nodes=2 --ntasks=8 --ntasks-per-node=4 --cpus-per-task=1 --cpu-bind=cores \
  apps/openmhd-mpi/target/release/examples/site-cover product 64 1
```

The [paired comparison](PAIRED_SITES.md) subsequently checked cell
metrics, paired orientations, moments and ordered supports. Recompute
the cover for new positions. A static distance certificate does not
bound intermediate contacts during motion or all the samples for a fit.
Keep coupled evolution, rollback and strong and weak scaling open.
