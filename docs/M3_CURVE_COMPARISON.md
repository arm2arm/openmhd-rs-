# Peano–Hilbert rank ownership

## Comparison plan, 11 December 2026

This test changes who computes a row. The same executable must produce
byte-identical scientific files, including checkpoints, with the serial
reference and either MPI partition. Exclude only the mesh ownership CSV from
that equality. Keep all existing per-case checks in
[the hybrid driver](../reana/m3/mpi_case.py), including signed swept exchanges,
periodic volume and flux budgets, mean field, gravity energy and momentum.
Verify that all participating ranks report the requested curve. Require
distinct Morton and Hilbert ownership on the jittered mesh, identical Hilbert
ownership after input reversal, and a single owner on the one-cell torus.
Record workload per rank and exchange bytes as observations. This comparison
sets no speed target and cannot qualify the 3D coupled solver.

Use [curve_cases](../reana/m3/mpi_matrix.py) with one REANA workflow per
entry. The six fixtures are the jittered periodic mesh, one-cell torus,
swept face flip, 3D curl and ALE fluxes, 2.5D Alfvén wave and 256-particle
direct KDK. Each has a serial control and four-rank runs of both curves.
Also reverse jittered input, exercise full halos, and run the wave and
reversed particle catalogue with two ranks of two Rayon workers. Each case
uses 4 GiB, one CPU per worker, one thread per external library, and the
same verified release binary. Check formatting, strict Clippy, unit tests
of the curve and the locked MPI build before launching the cases.

## Additional time-bin comparison plan

[Six more workflows](../reana/m3/mpi_matrix.py) use the same jittered 4³
field fixture with eight short steps in one octant. In code time units the
macro interval is 1/128. The eight cells have a bound of 1/1024, the others
1/128. At a synchronized epoch choose the coarsest admissible dyadic bin
0–3 and refine until face neighbours differ by at most one bin. This follows
the scheduling convention in [draft #100](https://github.com/arm2arm/openmhd-rs-/pull/100).
For a cell in bin b count 2^b closes. Charge each geometric face once to the
smaller persistent ID at the faster of its two rates. Retain the unit-cost
geometry cut and compare it with a new cut using those integer event counts.
Use that second cut for the actual field operators. Compare both curves with
and without weighting against a serial reference, including a reversed
Hilbert catalogue. Require identical scientific bytes, identical per-ID bins
and weights across curves, and identical owners after reversing the input.
Report predicted work, rank communication and actual single-epoch row counts
separately. This does not evolve a subcycle or predict wall-clock speed.
Keep the same resources and build checks as above.
