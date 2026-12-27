# How much compression occurs before the cold fold?

Registered on 27 December 2026 UTC. The [fixed-cell histories](../../shock-profile/README.md)
lose entropy in some layers before the analytic cold map folds at
a = 0.4. The [short material reference](../RESULTS.md) conserved
mass and closed its mechanical budget. Follow that reference over a
longer interval to separate reversible compression from changes in
entropy. It has no dissipation or remap. A steep gradient in this
model cannot qualify a shock or determine its heating.

## What stays fixed

Use the [same initialization, equations, clocks and binary64 units](../PROTOCOL.md).
The periodic comoving side, G and H₀ are one. Use the same
Einstein–de Sitter expansion, 16% gas, γ = 5/3, comoving sound
parameter 0.018, initial scale factor 0.25, displacement amplitude
0.625 and fixed spline softening 1/16. Gas layers start at equal
widths with their original material masses and continuous piecewise
linear canonical velocity. Dark matter particles have equal masses.
There is no magnetic field. Retain the fully integrated gravitational
loads and periodic inertia matrix. Pressure work uses the adiabatic
secant. The exact drift and kick factors have ratio K/D = √(ab)
on [a,b]. Do not change the path quadratures, Picard convergence
test or ordered-layer requirement.

## Release order

Use the six pairs N = 16, 32, 64 and CLOCK = 192, 384. One locked
offline Linux release of sheet-force drives all stages. Use release
mode with LTO off and 16 codegen units, formatting and strict Clippy.
Run each Rust test of the material module, including the endpoint
and rejection checks, and each Precursor method separately on REANA.
Stage material.py, precursor.py and test_precursor.py flat.
Use one CPU and thread per case including BLAS, OpenMP and Rayon.
Use 1 GiB for Python controls and 2 GiB for Rust controls and runs.
Submit all ready peers concurrently. Preserve every workflow,
requested and observed resources, output digests and failures.

* After the controls, replay the six short histories to END = 1.
  Require their full original records, including the initial states,
  steps, all edge loads and closing states.
* After all six pass, run from the same seed through END = 48.
* After all six pass again, run from the seed through END = 98.
  This ends at a = 0.3990756424, the last common epoch before
  0.4 on the 192 clock. Stop there even on success.

At each release the requested boundary is a = 0.25 × 2.5^(END/192),
after END × CLOCK/192 steps. Each later history must reproduce its
entire earlier stream, except the count in the header and the
earlier terminal marker. Check both raw and archived hashes. Any
process, inventory or numerical failure holds the next stage.
Retain the original trajectory and report stops. Do not retry
physical failures with a modified clock.

~~~sh
./solver TEST --exact --nocapture
python3 -B test_precursor.py Precursor.test_NAME -v
./solver material N CLOCK
timeout 1800 ./solver precursor N CLOCK END
python3 -B precursor.py rows --through END
~~~

## Checks and reporting

Apply the [same checks](../PROTOCOL.md#independent-review-and-decision)
to every state and every step. Independently reconstruct the
gravitational field, both path rules, impulses and pressure work.
Retain all original tolerances, including 10⁻¹¹ absolute for each
work identity, positive pressure and widths, unaltered masses,
particle and gas order, reflection and net momentum. Because this
reference is isentropic, require each local entropy ratio to its
initial constant and the total thermal energy divided by its
adiabatic prediction to be within 10⁻¹⁰ of one on both sides.
Keep the signed raw expansion defect in addition to the mechanical
identity. Never subtract its predicted quadrature offset from the
reported raw total.

Report the two central widths, central mass divided by their combined
width, volume-averaged central pressure, minimum particle spacing,
the largest compressive velocity jump divided by local sound speed,
and the largest compressive strain. Compare the same 16 material
intervals for each adjacent pair of grids and both clocks. These
are diagnostics. The [earlier density exception](../RESULTS.md#why-the-largest-density-difference-grows)
remains in force. A compression ratio or agreement under averaging
cannot establish convergence of a shock or of its entropy jump.
