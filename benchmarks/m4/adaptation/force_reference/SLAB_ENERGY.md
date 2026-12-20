# Distributed binding energy for volume CIC

20 December 2026 UTC · [Slab long force](../../../cosmology/treepm/SLABS.md) · [Particle placement](INTERLACE.md)

The adaptive example still evaluates the periodic potential on a
complete replicated grid after distributing the kicks. Test the scalar
energy calculation separately. The two full complex arrays used by
the serial diagnostic each contain N³ entries, even on an empty rank.
For this test keep the existing periodic volume weights, zero-mode
removal, density compensation, particle self term and gas self binding.
Use binary64 and the existing comoving code convention for G and box
length. This diagnostic does not supply the short-range tree term.

## Protocol before measuring

1. Compare both energy terms separately and bit for bit with serial on
   grids of side 3, 4, 5, 8 and 11. Use translated weights, particles
   across periodic boundaries and gas alone. Reuse the independent
   signed-mode controls for the interlaced rule. Reject invalid masses
   and gravity. Keep the existing serial force and energy tests.
2. On two nodes check 5³ and 8³ with plain volume CIC, the compensated
   band, interlacing and gas alone. Use 1, 3, 4 and 9 ranks with at
   least one multi-worker layout. Include ranks with no owned cells,
   particles or grid planes. Check both energies, all grid counts and
   the finite lag table. Require a collective rejection and exact retry
   after a change to the shared mass map and each damaged peer phase.
3. Preserve the deposited and point terms separately in the receipts.
   Report resident grid sizes, elapsed time and payload, including
   overhead of the two-scalar ordering pass. A pass establishes a
   diagnostic on this mesh and law. It cannot establish physical
   convergence of the force, conservation through collapse or M3
   completion.

## Execution and storage

`VolumeCic::distributed_binding` checks the same gas map on every rank
and takes a disjoint rank-major particle slice. It returns two global
scalars and the local grid counts. The diagnostic reuses the gas and
particle deposition and the distributed forward FFT. In the spectral
slab multiply the unfiltered squared amplitude by the kernel with the
filter applied once. Send these terms back to contiguous z planes in
the serial order. Only the kernel needs an inverse FFT.

The two CIC supports of a particle shifted by half a cell differ by
at most two nodes along each axis. Broadcast only those periodic
kernel lags, at most 5³ complex numbers. Use the same real and
imaginary stencil products as in the serial diagonal. Finally each
rank adds its spectral and particle contributions in order and
broadcasts two running scalars. This last pass costs P broadcasts
for P ranks. No rank assembles a complete potential field from peer
planes. The caller still supplies a complete gas weight map.

## Comparison on nnewl2

At `e6748de4` Slurm 7336 passed 53 tests and failed the gas-only
bit comparison at 19:49:37 UTC. The serial empty sum returned −0
and the distributed accumulator returned +0. Using the same initial
sum identity kept the bitwise requirement. All 54 cosmology tests
passed at 19:53:03 UTC on `bf99c445` (7346). The elapsed time from
failure to the independent multi-rank verdict at 19:57:42 UTC was
8 min 5 s. Review also exposed an overflow case. An unpaired
assignment must check the squared zero-mode amplitude even though the
kernel is zero there. Removing the mean earlier could hide overflow.
The correction at `f0cee001` preserves the force convention and the
paired unpacking. The unpaired scalar diagnostic now checks the
same arithmetic as the serial code.

All 55 cosmology tests passed in 7356. Runs 7367–7370 required
collective rejection at eight masses of 2×10¹⁵³ each on both grids
before retrying with ordinary masses. The deposited and diagonal
terms were identical to the serial results on all 32 combinations
of law, size and layout. A mismatch in the shared mass data and five damaged
peer phases were also checked on the interlaced grids. All ranks
rejected the invalid calls and the clean retries matched serial.

| Ranks × workers | Max real nodes | Max Fourier nodes | Peer bytes | Lag bytes | Ordered sum bytes | First µs | Corrected µs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 × 1 | 512 | 512 | 0 | 0 | 0 | 377 | 372 |
| 3 × 2 | 192 | 256 | 34,992 | 4,000 | 96 | 829 | 835 |
| 4 × 1 | 128 | 192 | 41,744 | 6,000 | 192 | 665 | 747 |
| 9 × 1 | 64 | 128 | 61,744 | 16,000 | 1,152 | 840 | 38,946 |

This table uses the interlaced 8³ case. Peer bytes are measured
application receives. The two broadcast columns are calculated
logical receives across all ranks, 16(P−1) times 125 and P
respectively. These counts exclude agreement, reduction and MPI
protocol overhead. Each time is the slowest rank's elapsed time in
one call, including the ordering pass. The unusually slow nine-rank
call is retained. The multi-rank jobs used two nodes. They were all
slower than one rank on this tiny mesh. The verifier runs a serial
comparison on every rank, so its process RSS cannot establish a
memory reduction.

## Reproduction

[First receipts](../../../../tests/reference/m4_adaptation/bf99c44576/binding.json) ·
[Overflow and retry receipts](../../../../tests/reference/m4_adaptation/f0cee0014d/binding.json)

Use Rust 1.85.1, the locked manifest and Open MPI 5.0.10. Give each
worker a private core and disable nested threading. Run the independent
commands on separate allocations. Use the same settings for the
other two layouts from the table. Archive check 7374 passed all four
tests, including deliberate deletion and a one-bit mutation.
The verifier checks the force comparisons, grid counts, signed terms, rank placement and rejections.

```sh
cargo build --manifest-path apps/openmhd-mpi/Cargo.toml --release --locked --example pm-slabs
exe=apps/openmhd-mpi/target/release/examples/pm-slabs
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
RAYON_NUM_THREADS=1 mpiexec -n 1 "$exe" 1 --binding
RAYON_NUM_THREADS=2 mpiexec -n 3 "$exe" 2 --binding
d=benchmarks/m4/adaptation/force_reference
python3 -B "$d/test_binding.py" -v
python3 -B "$d/test_binding.py" --report
```
