# Moving clock migration across a Peano–Hilbert cut

This control exercises an open local-step window on the periodic irregular
4³ Lloyd shear with mixed bins, end time 2⁻¹⁹ in code units,
and step caps of 2⁻²¹ and 2⁻²². The fixture uses
binary64 ideal MHD, γ = 5/3 and unit permeability. The accepted first ring
defines the oriented face order. Solver arithmetic, magnetic reconstruction,
fluxes and the native checkpoint representation are unchanged.

Run the hybrid example with one MPI thread per rank after a release build.

```sh
cargo build --manifest-path apps/openmhd-mpi/Cargo.toml --release --locked --example moving-face-faults
OMP_NUM_THREADS=1 RAYON_NUM_THREADS=1 mpiexec -n 4 apps/openmhd-mpi/target/release/examples/moving-face-faults direct handoff
```

The first two advances must match the serial report and checkpoint. With
flux pending, damage the cell and face output, the migrating ledger, a flux
sample and a cursor separately. Every rank must reject all five attempts and
reproduce the serial pending bytes. Retry the weighted cut, write exactly
those bytes on rank zero and on the last rank, then compare the next two
updates with serial. Inspect the migration counts to distinguish a changed
partition from a no-op.

Each `HANDOFF` record contains the rank, stage, global row count, produced,
kept, received and sent rows, allocated route capacity in bytes, and the old
owner-array and vector-header lower bound in bytes. Sum sends and receives
across ranks and require equality per stage. The previous left owner produces
each history. A distinct old right owner that remains subscribed reuses its
own sample. A cell has one successor. A checkpoint has one writer. The
`WRITERROUTE` records in the owner driver add the tick index after the rank.
Report writers separately since they assemble the full native image.

The threaded geometry test also changes an off-rank endpoint, removes an
endpoint pair and introduces an invalid cell on an idle rank. A failed
exchange must preserve every volume, incident sweep and generation. A valid
change and its inverse must reproduce independent captures.

Direct peer routes retain producer and peer lists. Dense transports remain
controls. Each rank still scans the global ordered face stream and retains
the owner map, common geometry and some shared state. Route capacity excludes
the MPI payload, checkpoint bytes, resident history and allocator overhead.
These controls alone cannot establish total memory savings, distributed
geometry, scaling, or M3 acceptance.
