# Is the low Q reproduced from the cells?

29 December 2026 UTC, after the completed 256² seed 1 history at
γ = 5/3 and Ωτ = 50 gave mean Q = 2.45589 below 2.55, before fetching
its maps. This is a read-only check on that failure. It cannot change
the gate or qualify magnetized simulations.

Use all 17 native hydro map files at Ωt = 200, 225, …, 600, from
the same output directory as the history at 533b933fe. The first
256² little-endian binary32 values are cell densities and the second
256² pressures. Require positive finite states and exact length.
With binary64 sums form the arithmetic mean of √(γP/Σ) and divide
by 0.2π times mean Σ. Require mean density within 1e-6 of 1 and
agreement in both pressure and Q with the simultaneous history row
to 1e-6 relative, allowing for binary32 map precision. Retain all
differences and hashes. Report the trapezoidal mean on these sparse
times and on the full history, and the same means in each 100-unit
quarter. No limit on time subsampling or individual quarters' Q.
Test the two-cell nonuniform formula, truncation and nonpositive
input in separate one-CPU 2 GiB REANA workflows before the reduction.
