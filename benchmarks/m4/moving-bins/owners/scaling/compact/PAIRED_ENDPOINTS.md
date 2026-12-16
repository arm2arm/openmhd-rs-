# Pairing irregular endpoints on incident ranks

On the 16³ sheared mesh, each of eight ranks clipped 512 cells and
reconstructed at most 465 remote certificates. The previous global
replay decoded all 4,096 cells on every rank. The change cut the
largest count of exact cell reconstructions by 76.1% on this fixture.
All 32,746 faces matched the complete reference.

The solver still publishes one measured record for every cell and
one copy of every shared face to every rank. On the 16³ fixture this
accounted for 106,502,046 of 119,848,458 received bytes. That transfer
makes the new path expensive. The mixed gas comparison below found
no speedup. M3 remains open.

## Where the change applies

The experimental topological owner Lloyd path uses this operation when
a mixed tick requests incident supports for an irregular mesh. The
existing product, synchronized and complete-support routes remain
available. The registered 8³ and 16³ coupled waves take the product
route and serve as regression controls. The irregular 16³ measurement
here covers geometry only.

1. Reconstruct the owned generators from the original path, accumulated
   drift and integer windings. Check the narrow periodic halo against
   that path. If an imported certificate needs another generator, all
   ranks retry with the wider search.
2. Each cell owner clips once. Exchange sealed moment summaries in
   permanent ID order and retain the original volume, vertex and
   predicate checks. Send the exact defining triples directly to ranks
   owning the other sides of the faces.
3. Pair the opposite sides locally. The positive incidence publishes
   the measured binary64 face and its lattice translation. A periodic
   self-pair has two incidences and a single publisher.
4. Bind the publication to the drift generation and cell ordinal.
   Each producer checks its own digest and all ranks check the ordered
   tile digest. Compare the incident records byte for byte against the
   locally paired faces before rebuilding global incidence and closure.
   Keep the exact vertex supports only for incident faces.

A failed inventory check or mismatched metric aborts the build. The
global stencil, sweep and clock consumers still require the ordered
geometry. Removing those dependencies is the next step toward a
distributed catalogue.

## One-node geometry checks

The [geometry runner](endpoint_pair.sh) compares a wrapped sheared
endpoint to a complete-coordinate build on the same Peano–Hilbert cut.
Both paths use periodic boundaries and the same exact clipping model.
The MPI executable compares every cell, face, incidence, winding and
retained vertex support. Jobs 5227–5229 used eight unshared CPU cores
on one nnewl2 node. Each is a single sample with the candidate first.

| Job | Cells | MPI × Rayon | Peak sites in index | Peak owned + imported clips¹ | Faces | Received bytes, paired / full | Slowest rank seconds, paired / full |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 5227 | 4³ | 4 × 2, one idle rank | 64 | 64 | 510 | 960,242 / 286,416 | 0.063 / 0.350 |
| 5228 | 8³ | 4 × 2 | 512 | 282 | 4,069 | 7,013,679 / 2,284,584 | 0.335 / 0.389 |
| 5229 | 16³ | 8 × 1 | 1,728 | 977 | 32,746 | 119,848,458 / 42,897,232 | 4.277 / 5.914 |

¹ Counts include imported cells whose polygons are needed to pair
faces. The indexed site count also includes candidate generators.
None of these cases used a wide retry. The communication counter
excludes digest agreement collectives and transport overhead.

## Coupled checks

On the same eight cores, job 5230 ran the previous solver and the
candidate on 4³ irregular moving cells with four ranks and two
workers per rank. Both finished all 16 ticks. The physical history
and 11,214 comparable checkpoint bytes matched. Received traffic
rose from 15,848,896 to 24,280,756 bytes (+53.2%). The largest
per-rank advance time rose from 11.942 to 12.108 seconds (+1.4%).
The timing is a diagnostic from one pair.

The [REANA runner](../../../../../../tests/reference/m3_paired_endpoints/8c7cb16a4e/endpoint_case.py.txt)
checked the same 17 cases as the [previous solver](MIXED_MOTION.md).
The two-rank prefix stored 32 pending cells and four ranks completed
the remaining 14 ticks. Three and eight ranks exercised rollback
after migration. On each build, the serial and parallel final files
agreed. Across builds the comparison verifies the binary identities,
checks both checksum layers, then compares every remaining byte of
the four distinct checkpoints. Magnetic divergence diagnostics on
the wave controls were unchanged.

[Endpoint accounting](endpoint_rows.py) checks the global publication
count, local and remote byte totals, 216-byte moment envelopes and
one retry vote per rank per tile. The 4³ fixture has one tile. For
the two rejected ticks, the comparison counts both attempts in the
work and receive totals. It preserves the raw counters in the archive.

## Reproduction and limits

The [archive](../../../../../../tests/reference/m3_paired_endpoints/8c7cb16a4e) binds candidate
`8c7cb16a4ecc443d9204c2c61a10f97933b6f48c` to comparison
`edd5d603e2588eb92d70f225b8e934e94552db27`. The [paired gas script](linked.sh)
uses the two release executables on the same allocated cores.
The Slurm samples include the measured affinities with node names
removed. The REANA records use hashed workflow identifiers.

Job 5226 passed 216 vector-potential and 160 moving-mesh unit tests.
REANA passed formatting, strict Clippy, 1,021 workspace tests and
three MPI library tests. Its workspace left ten release cases ignored.
Job 5231 passed 266 offline tests, including the damaged-record tests.
Run the archived comparisons with Python 3.12 from the repository root.

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_paired_endpoints.py -v
```

These comparisons test implementation consistency. They do not
establish accuracy on a new physical problem, a distributed
synchronized parent or repeatable two-node speedup.
