# Periodic gas driver with separate MPI processes

Apply [the registered comparison](PROTOCOL.md) to the real command line
after the in-process controls. Use the same binary for all rank counts.
In addition to the nonuniform local fixture, exercise the uniform seed
and file layout of the actual expanding box.

## Input and run plan

Generate a cold, deterministic catalogue on each REANA worker. Use
128³ equal masses with the box mean density and the last axis fastest,
cell-centred coordinates, and a transverse peculiar velocity with
components 8 sin(2π y/L), 4 cos(2π z/L), 3 sin(2π x/L) km/s. The
centre-of-mass velocity vanishes analytically. Use L = 50 Mpc/h, group
eight sites per axis (16³ gas and 16³ dark), the native Ωm = 0.308,
Ωb = 0.0482, H₀ = 100 h km s⁻¹ Mpc⁻¹, and initial a = 1/64.
Retain the seed, units, entropy switch and angled motion of the
[single-process field](../PROTOCOL.md).

Run the reference `gas-magnetic` on one process and the opt-in
`gas-magnetic-mpi` on one, two and three processes with 0 and 1e-14 h G
comoving along z. Use one thread per rank. End at a = 0.0162. Restart
the nonzero-field case on three ranks from two, and on two from three,
stopping first after the first native step by using its wall-time stop
with zero hours. Both legs run in the same case directory. Keep an
uninterrupted comparator. Repeat from the first saved state with damaged
field data, wrong seed, a changed gas file and mismatched motion. A
failure must precede any further step or history publication. The shared
clock is mandatory. A request for dark blocks must fail without stepping.

## Comparison

Require finite gas and dark state, positive gas mass and thermal energy,
and complete label coverage. Measure the state, comoving field, integrated
magnetic work, heat, expansion energy, fallback count and the two divergence
diagnostics of the native history. Keep wall time separate. Include the
ordered potential and heat accounts as well as gas and magnetic energies.
Compare the same accepted steps. Apply the 1e-11 criterion in the parent
protocol. Also report whether binary records match exactly. At zero seed
the two divergence ratios have a zero denominator. Require a zero field,
zero magnetic energies, work and heat, and the same undefined ratios.

Record per-rank field and two-ring stencil sizes, peak resident memory,
MPI traffic, and time for full accepted steps. The small shared-worker
jobs test parity and storage. They do not measure cluster strong scaling.
Keep all #550 external misses on record. A missing measurement or failed
comparison prevents qualification.
