# Record MPI placement with source profiles

30 December 2026 UTC. Add a shared-memory communicator report
to the existing profiled box driver. Keep domain discovery outside
the timed driver and retain the same physical arguments and
work policy. Before entering the driver require rank agreement
on the selected profiling mode. Identify each domain by its
minimum world rank. Report the local rank in world-rank order,
domain size and global size. MPI shared-memory domain count can
differ from the number of physical hosts. Never infer hosts from
rank counts, process IDs, CPU allocation or timing.

Require formatting and strict Clippy for the MPI example. Run
independent reader controls for cyclic and uneven placement,
false leaders, missing or duplicate ranks, malformed phases and
inconsistent domains. Use one REANA job per control with one
CPU and 1 GiB. Require these controls before physical comparisons.

Run a 16³ empty-owner case on eight ranks. Require all domain
records and equality of all non-timing output records to the
[single-pass experiment](../single-pass/README.md).
Then run the matching 32³ four- and eight-rank cases and the
four-to-eight restart concurrently. One workflow per case with
a CPU per rank, one thread per process, 12 GiB and the existing
900 second bound. Require the exact archived physical state and
checkpoint inventory, complete ranks and phase rows, wall time,
peer traffic and peak resident memory data. Stop on failure.
Report one observation per layout. Do not extrapolate multi-node
scaling from a single domain.
