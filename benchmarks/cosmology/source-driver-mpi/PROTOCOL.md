# Distributed sources from the normal gas-box command

Registered 30 December 2026 after `73420a700`. Use the real
`cosmic-box-mpi` binary, its ordinary output directory and the
[distributed checkpoint](../source-restart-guards/PROTOCOL.md). Retain
the single-process stellar, wind and hole options. Keep the original
source-free gas and dark options. This is a separate check of the
user-facing driver and its tables, including ranks with no gas.

## Inputs and sequence

Use `stars-zero-uv --dense 16` in the same 50 comoving Mpc/h periodic
cube and flat Ωm = 0.308 background as the original dense source control.
Start at a = 0.01, with moving cells, γ = 5/3 and binary64. Use h = 0.678,
a 10⁻¹² target in 10¹⁰ solar masses/h, key 17, K08 at a = 0.0101 around
dark index 4095 and a radius of 245 physical kpc/h. Use dark short steps
with η = 1 and maximum bin 8. This nearly uniform input need not populate
a fine bin. See [the inhomogeneous mixed-clock control](../active-k08-clocks/README.md)
for fine pair kicks.

1. In two separate jobs run three ranks through a = 0.010101 and two
   ranks through a = 0.0101. Check seed assembly, positive stellar mass,
   and heating after the first boundary, including the host threshold.
2. Transfer the two-rank output unchanged and resume to a = 0.010101
   with three ranks. In a separate job attempt to change the next clock
   and require refusal with the committed files unchanged. Compare the
   actual checkpoint bytes or decoded fields to the uninterrupted run.
3. Exercise the ordinary thermal source without a sink on a 4³ dense
   fixture with empty owners, using the same h, target and key at
   a = 0.0100001 and a = 0.0100002. Change from two to one MPI process.
   Refuse distributed wind requests before creating outputs.

Require one row per accepted step in the global tables, a complete
sequence of unique birth IDs across the writer files, finite rates,
positive gas mass, the original 10⁻¹¹ transfer and mass limits, and
K08 heat = 0.005 × accreted mass × c² on active steps. Compare the
source rows and orbits independently of wall times. Keep all mismatches.
Require one CPU per MPI rank, 8 GiB, single-threaded numerical libraries
and independent concurrent REANA jobs per ready case. Recheck the
single-process driver and collective tests separately. This fixture has
neither magnetic forces nor realistic initial cloud abundances.
