# Indexed clipping across two tiles

This additional control exercises the 512-owner tile boundary independently
of the mixed-clock trajectories. The [driver](../../../../../apps/openmhd-mpi/examples/indexed-clip.rs)
uses 576 jittered periodic cells on an 8 × 8 × 9 grid in a unit cube,
binary64 coordinates, nonzero image windings and exact dyadic predicates.
Use the large geometry feature. Compare the indexed serial reference
with the Peano–Hilbert split across two nodes. Count cells in the left
half twice as heavily as cells in the right half.

Require one clipping task per generator, two tiles, identical predicate
and contact counts, volume closure within 1e-10 and matching SHA-256
fingerprints of all cells, faces, incidences, quality fields and active
vertex planes on every rank. The fingerprint uses round-trip Debug
formatting within one build. Exclude only the process-local epoch handle.
Report payload including the MPI row framing and separate the indexed
geometry result from the coupled fixed-incidence test.
