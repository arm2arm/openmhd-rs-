# Which interactions leave work behind on moving magnetic cells?

Registered 29 December 2026 UTC, before execution. Retain the [parent
limits and failures](../PROTOCOL.md), [comoving variables](../../../magnetic-expansion/CONVENTIONS.md)
and [earlier instantaneous comparison](../../adjoint/RESULTS.md). The latter
changed the physical force substantially to close a different work identity.
Here no acceleration or energy is changed to force closure.

## Inputs and decisions

Use the parent expanding offset seed, same pressure, velocity, guide,
27 particles, drift, kick and expansion order, f64, G = 1, unit periodic
cube and EdS clock. Refine only the gas along x to n × 3 × 3 product
cells, replacing the initial x spacing and sinc argument by 1/n and π/n.
Keep the full 30³ Gaussian split TreePM (tree) at n = 3 and try n = 6
within the original work budget. An allocation rejection there is a
reported missing comparison. For a separate spatial ladder retain only
the Gaussian long component (long), including its particle self subtraction.
Hold the PM side, smoothing length, particle sampling and clock fixed.
This comparison does not approximate the missing short term by zero on
the original trajectories. It evolves a different smooth gravity law.
Use the same integrated volume CIC, reciprocal forces, shared-face curl,
limited faces and fluid-driven plane motion as the parent.

Run the following groups after format, locked offline release build (LTO
off, 16 codegen units), strict example Clippy and all example Rust tests.
Use one concurrent REANA workflow per ready test or case with one CPU,
one thread including Rayon, OpenMP, BLAS and test runner, 2 GiB and a
900 s case timeout. Run the new reader controls independently (1 GiB)
before using that reader. Require each release's native and arithmetic
checks before progression. No escalation to collapse or matched boxes.

1. Reproduce the expanding tree guide defects at n = 3 on 2 and 4
   steps to 1e−14 absolute against the archived sums. Run long uniform
   n = 3 with 2 and 4 steps. Require density, pressure, speed, acceleration
   and comoving flux errors ≤ 1e−10. Start φc = 1e−4, A = 0. Check
   φc(end)/φc(0) against exp(−0.15 cs WIDTH/r) within 1e−10 with
   cs = 0.25, r = (3V/(4π))^(1/3). Require decreasing absolute error
   unless both are below 1e−13.
2. Run tree guide at n = 6 on 2 and 4 steps, tree zero at n = 3 on
   4 steps, and long at n = 3, 6, 12, 24 on 2 and 4 steps with guide
   and gauge seeds. Gauge adds Ac,x = 1e−4 sin(2πx), initially φc = 0.
   Require a generated scalar above 1e−10, and gauge vs guide differences
   in final Bc and q at matched IDs ≤ 1e−10 absolute. This excites
   longitudinal cleaning on a moving mesh. It cannot certify oblique
   gauge control. Require decreasing absolute long guide work defect
   and decreasing error in the field response below from 12 to 24 on
   both clocks to claim evidence for spatial improvement. Report every
   adjacent ratio, including failures. These last comparisons are
   research outcomes, never tolerances for C2 qualification.

## Measurements

Split each endpoint force and binding into long gas self, cross and
point pairs via independent source solves. On full runs evaluate the
short cross term separately, then obtain the two short self accelerations
by subtraction on their respective targets. Check each component's
net force and total U − ΣmΦ/2 to 2e−11, the decomposed force and
energy sums to 1e−11. For each component c use

    R_c = Σ_kicks K Σ_i m_i g_ic · (q_i,before + q_i,after)/2
          + (a+b)/2 (U_c,close − U_c,open).

Use the actual full half kicks in the midpoint velocities. Report the
gas and particle portions separately. Require ΣR_c to reproduce the
direct energy defect Δ(E*gas + Kdm) − ΣW_B + (a+b)ΔU/2 to 1e−14
per step. Test the hypothesis that gas-containing interactions dominate
by comparing signed residuals to the point-only sum. Report the sign
and fraction remaining after omitting the short terms on each actual
trajectory separately from evolving long alone. Retain face transfer
work using endpoint aΦ. No deposition of an energy residual into heat.

Check positive pressure and density, stage solve residual ≤ 1e−9,
GCL ≤ 1e−12, conservative face incidence including induction targets,
gas and particle kick work and source work against the original
1e−10 budgets, source scaling of A, B and φ, relative mass errors and
absolute combined momentum drift ≤ 1e−10. Require measurable deformation,
face transport and initial gas force > 1e−10 for offset seeds. Require
identical second-half records and final native bytes after midpoint
restart for all four-step cases. Record maximum V^(1/3)|div B*|/(√a Bguide)
over all endpoints using independent cell least-squares trace, arithmetic
face and limited face fluxes. Record the difference between curl B* and
the conservative target separately. Small divergence in this transverse
geometry is weak evidence.

Compare the cosine fundamental of Bphysical,y a²/Bguide − 1 integrated
over actual boxes to the short-time continuum prediction 2π × 0.06 × WIDTH.
This follows from ∂τ Bc,y = −∂x(qx Bc,y) at τ = 0, with O(WIDTH²)
unmodelled. Check net physical flux through the periodic section via
the volume mean of Bphysical a², with relative tolerance 1e−10.
Also measure RMS fractional change of Bphysical,y times physical xz
area of each box. The planes exchange mass, so this is not an exact
material surface. Report all temporal changes and preserve unresolved
biases. No general frozen-in flow or heating criterion follows.

    ./solver TEST --exact --nocapture
    timeout 900 ./solver power tree|long uniform|zero|guide|gauge N STEPS
    python3 -B test_power.py Power.test_NAME -v
    python3 -B power.py rows first|all
