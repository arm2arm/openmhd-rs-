# Resolution of the cooled radial mode

Registered on 27 December 2026 UTC after the [two failed 64² comparisons](RESULTS.md).
Diagnose spatial resolution with the same bounded initial-value problem
and an independent three-grid ladder. No longer run is released.
Keep the original verdicts and the full [physical and numerical
specification](PROTOCOL.md), including the eight signed quadratures,
operator, cooling split, contact flux and CFL checks. No change of
step on rejection. Retain all failed jobs.

For both γ = 2 and 5/3, repeat the four homogeneous controls on 32²
with their original clocks. Then use the following perturbations.
The new main step is half the previous one, chosen to accommodate
the explicit diffusion and face CFL bounds on 128². The endpoint
stays at Ωt = 6, with 97 samples and the final full set of cell
integrals. Each trajectory starts fresh.

| Mode | Grid | Steps per unit time | Seed | Purpose |
| --- | --- | ---: | ---: | --- |
| wave | 64² | 128 | 10⁻⁵ | Reproduce the original failed finest grid |
| half | 32² | 256 | 10⁻⁵ | Reproduce the previous time control |
| half | 64², 128² | 256 | 10⁻⁵ | Refine the spatial grid at the common step |
| quarter | 64² | 512 | 10⁻⁵ | Halve the step once more |
| faint | 64² | 256 | 5 × 10⁻⁶ | Halve the initial amplitude |

Compare every ROW and CELL in the four controls and the four repeated
perturbations byte for byte with the [first archive](rows/). The
header and checkpoint contain the build identity. Check the new
binary against its own receipt. Keep all earlier single-case limits
and both RK4 references. On the half-step family, apply the previous
rules at 32², 64² and 128². Require strictly falling positive E, order
at least 1.5 across the two doublings, E and leakage below 5% at
128², initial decompression, D(6) > 1 and relative error of D(6)
below 5% at 128². At 64² both quarter and faint must differ from
half by less than 0.002 in the original normalized trajectory norm.
Report the difference of wave and half separately. Integrate the
four linear rates of the measured coefficients by Simpson quadrature
at both sample spacings 1/16 and 1/8. Their signed residuals and
the endpoint coefficient errors are diagnostics without acceptance
limits. These residuals combine all face and source terms. They do
not isolate any one operator.

Require the original [failed review](results.json) and [passing
nulls](nulls.json) to reproduce exactly. Build as in the original
protocol. Run the three earlier Rust controls plus
`tests::refined_modes_keep_the_physics_and_change_one_control`,
the four original Python checks and the four tests of
`test_finer.FinerTests` separately on REANA. Use one CPU, one Rayon
thread, single-threaded BLAS and OpenMP, 2 GiB per Rust job and
1 GiB per Python job. Each ready independent case has its own
concurrent workflow. Require all preflight tests, then all four nulls
with `python3 -B finer.py finer --nulls`, before releasing the twelve
perturbations. Use `timeout 900 ./solver NAME N MODE` and the
original receipt and filename convention under `finer/`. Run
`python3 -B finer.py finer` for the final review. Preserve any
nonzero exit. Neither a passing linear comparison nor the laminar
stress prediction measures saturated transport.
