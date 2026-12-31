# Loading the original cold cosmological catalogue on MPI ranks

Registered 30 December after `8868bd4c5`. Test the distributed input
on the unmodified [128³ catalogue](../treepm/box128/README.md) with
SHA-256 `47bf5ff4615bc96c91deba8f7d54ba794fc0b49187660829ed0c3f8a43969aca`.
It contains 2,097,152 equal-mass particles at redshift 63 in the periodic
50 comoving Mpc/h cube. Use binary64. Keep the existing units, velocities
u = a times peculiar km/s, flat Ωm = 0.308, Ωb = 0.0482 and expansion
history. Join groups of 8³ neighbouring particles, preserving their
serial summation order. Split each joined mass into one gas cell and
one dark particle with the same centre of mass as in the
[gas-box initialization](../gas-box/PROTOCOL.md). Use a 32³ force mesh,
θ = 0.3, the original softening of 0.04 times the mean spacing, γ = 5/3,
moving Flow cells and the ordinary outer gravity clock.

Call the MPI box driver at one rank with the original CSV reader, then
with three ranks reading disjoint byte ranges. Start the two jobs
concurrently. Use thermal `stars-zero-uv`, h = 0.678, target 0.1 in
10¹⁰ solar masses/h, key 17, no winds, no inserted black hole or magnetic
field. End at a = 0.016. There are no preloaded clouds or stars. Report
any draws without a minimum SFR requirement. This is a short test of
cold start and first steps, far short of a resolved galaxy.

Require the same initial and final ID-ordered gas, dark and stellar
records. Check both file digests and per-block digests on the outputs,
closure of initial mass, baryon and metal budgets, and differences of
source transfers at the [original relative limits](../stellar-mpi/PROTOCOL.md).
Report any disagreements. Check the distributed read volume and the count
of raw, grouped and routed rows. Preserve the canonical order, including
the original lattice order inside a tied Morton key.

Before the two physical cases, use small deterministic Rust controls with
irregular CSV rows, permuted IDs, uneven ownership, periodic wrapping,
duplicate and missing IDs, truncated records and a bad row visible to
only one peer. Check the results against direct grouping. Stage each
test separately with one CPU and 3 GiB. For the physical cases use one
CPU per MPI rank, 8 GiB per job and one thread per numerical library.
Use independent concurrent REANA workflows for ready cases. A failed
physical check cannot be promoted by changing the input or limits.
