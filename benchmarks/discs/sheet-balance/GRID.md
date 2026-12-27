# Separate grid dependence from time sampling in the short shear window

The [rejected γ = 2 interval](RESULTS.md) and its 10% limit remain on
record. The largest term was the contribution of the contrast-dependent
flux blend. The new question is whether refining the grid decreases
that contribution at fixed time step. No duration beyond Ωt = 4,
turbulence qualification or further stage is authorized by this test.

Use the [original two initial conditions](PROTOCOL.md) and
[stage observers](STAGES.md), changing only the number N of cells
along each side and the number R of equal steps per Ω⁻¹. Use the
original equations, units, conserved quantities, β, transport
coefficients, gravity and boundary treatment. The physical area
remains 64. Use both γ = 2 and γ = 5/3 at each combination of
N = 32, 64 and R = 128, 256. Record 16 equally spaced samples per
unit time plus the initial sample. Save all 4R step boundaries
and three instantaneous stage powers per step. Report windows
[0,1], [1,2], [2,3], [3,4], each with 17 trapezoid samples.
Retain the N = 32, R = 64 histories as earlier references.

Require exact observer-on versus observer-off native checkpoint
equality every step within each workflow. Check each sample and
energy identity with the original bounds. Different executables
embed different digests in their checkpoints. Compare scalar data
between builds and keep the original cross-build mismatch on record.
Use the unchanged cooling-law error below 0.001 and the original
residual magnitude below 0.1 times cooling in each window. Report
all failed windows. There is no requirement of monotonicity and no
extrapolation. Report signed changes with resolution at both rates
and with step size at both resolutions, including the blend term,
the total residual divided by cooling, α and mean Q. The measured
blend power is one part of a flux difference. It is not a correction
to the turbulent stress.

Before release, rerun the previous [failure reader](failure.py)
and verify the [stage report](stages/summary.json), including both
recorded checkpoint mismatches, unchanged sampled rows, and all
1,536 stage identities. On one locked Linux release, formatted and
Clippy-checked with LTO off and 16 codegen units, submit all eight
cases as independent concurrent REANA workflows. Give each one CPU,
one Rayon thread and 2 GiB. Keep BLAS and OpenMP single-threaded.
Run `timeout 900 ./solver --grid-work NAME N R` and preserve stdout
as `grid/NAME-N-R.txt`, with NAME equal to g2 or g53. Verify the
executable digest inside each job. From this directory use
`python3 -B grid.py grid` to reconstruct the power budget.
