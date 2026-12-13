# Spatial follow-up on the first joint build

Register after the amended 17-case screen, before starting these
four independent REANA runs. Use the same binary as that screen.
Keep a single 64³ force mesh, fixed spline softening 1/16, no opening
approximation, one common step, and identical initial functions as
the gas and particle counts increase together from 16³ to 32³ each.
This isolates the joint spatial sampling change from changing the PM
resolution. It does not isolate gas sampling from particle sampling.

Run the static offset signal to t = 0.04 in 16 steps and the
near-pressureless mode to a = 0.3125 in eight intervals. Apply the
same per-run checks as [revision 2](README.md), including the
0.1% static energy limit and 2% amplitude and 0.02 radian phase
limits in the expanding comparison. Report both work estimates and
the two separate amplitude errors. Do not assume a rate from two
samples. Require a smaller absolute static work mismatch at 32³
before proposing any larger fixed-grid test. Record regressions.
There is no full-volume crossing, nonlinear power or moving-mesh
qualification here.
