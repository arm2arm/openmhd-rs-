# Spatial and temporal convergence of the added heat

Registration on 27 December 2026 UTC, before the new runs. The
[previous common-epoch study](RESULTS.md) found decreasing heat on
the linear reconstruction and a peak at 16³ on Drift. It could not
establish a time trend from just two clocks. This experiment extends
both grids and clocks with **the same endpoint**. It leaves the
failed entropy checks of [the unmodified paired scheme](../paired-impulse/RESULTS.md)
in place. There is no longer evolution, new potential, shock test or
change to the initial energy.

## Controls

Keep the [paired gravity setup and limits](../paired-impulse/PROTOCOL.md),
[exchange](../entropy-viscosity/PROTOCOL.md) and [scaled rule](PROTOCOL.md).
Use a fixed periodic unit cube, Einstein–de Sitter expansion, G = H₀ = 1,
16% gas, zero magnetic field, γ = 5/3 and binary64 arithmetic. The
potential is integrated over layers with fixed ε = 1/16. Evolve N³
gas cells and N³ particles on a common clock. Retain the full 3D fluid
and both gravity kicks. Use both Drift and limited linear reconstruction.
The rule scales all impulses by the least feasible common multiplier.
Every other viscosity rule, restart protocol and production default
retains its existing scope.

Take the Cartesian product of both reconstructions, N = 16, 32, 64
and the four clocks below. The base log interval is ln(0.625/0.25).
Start at 0.25 and end at 0.25 × 2.5^(1/192). Stop each fresh run at
exactly J = C/192, with no restart read or written.

| C | J | Quantity varied |
| ---: | ---: | --- |
| 192 | 1 | Original coarse step |
| 384 | 2 | Two half steps |
| 768 | 4 | Four quarter steps |
| 1536 | 8 | Eight eighth steps |

Before releasing trajectories, replay the previous 24 cases, require
byte-identical JSON and require all previous physical controls. Build
a locked Linux release using `--features large-geometry-budget`, LTO
off and 16 codegen units. This is the [existing 64³ capacity](../SCALE64.md).
Run formatting and strict Clippy. On REANA run the twelve exact
[earlier checks](PROTOCOL.md#execution) and both new tests in
`infall::viscosity::common::tests`, `refinement_clock_matrix` and
`finest_clock_requires_eight_fresh_steps`. Require all tests in
`test_common.py` and `test_refinement.py` individually on REANA.
Use one CPU and 1 GiB per Python test, four CPU threads and 10 GiB
per Rust test. Require input, binary and output hashes and retain
failures. Give each test and independent case its own concurrent
workflow once prerequisites pass, with single-threaded BLAS and
OpenMP.

Use four CPUs, four Rayon threads and 10 GiB at N = 16, 32. At
N = 64 use eight CPUs, eight Rayon threads and 24 GiB. Set T to
the corresponding Rayon count. For limited linear insert
`--limited-linear` before `--paired-impulse`. For Drift run

```sh
./sheet-force --infall --threads "$T" --paired-impulse --common-viscosity scaled exchange.visc "$N" "$C" 0.0625 --stop-at-step "$J"
```

Name stdout and ledger files POLICY-scaled-N-C.csv and
POLICY-scaled-N-C.visc in a new directory, where POLICY is
`linear` or `drift`. Use `python3 -B refinement.py DIRECTORY`.

## Independent verdicts

Require both streams to match the eight overlapping trajectories in
[the original archive](rows/) byte for byte. Repeat the common-epoch
reader's checks on every step, including the thermal bound,
kinetic-to-thermal conversion, mass and work transfers, gas and particle
motion, reconstructed gravity, CFL and expansion. Retain all original
tolerances. Separately recover cell mass and momentum by integration
in the uniform mass label. Require the initial gas integrals and
particle masses to agree within 10⁻¹⁴ absolute in code units, particle
positions and velocities within 10⁻¹⁰. Require each minimum K/K₀ and
global thermal ratio ≥ 1 − 10⁻¹⁰ after each step. An invalid archive
or accounting failure and a failed physical criterion are separate.

For each trajectory let H equal the sum of heat gained in all viscous
exchanges divided by **that grid's initial thermal energy**. For each
reconstruction evaluate two new convergence tests.

* At each fixed C require H to fall strictly on both grid refinements
  from N = 16 to 32 to 64.
* At each fixed N require |H(192) − H(384)| > |H(384) − H(768)|
  > |H(768) − H(1536)|. A change of sign is allowed.

Each reconstruction retains its own verdict. Neither test defines
an order of accuracy, bounds the shock error or qualifies general
3D gravity. Report the excess heat above summed local deficits,
central entropy and restricted profile differences. Separately report
[initial unresolved kinetic variance and internal energy convexity](../entropy-projection/README.md)
using eight-point Gauss–Legendre integration per label interval and
two panels as a check. Use the refined values and report sensitivity.
These positive energy differences are excluded from the initial
gas state. Subtracting them from a measured history would change
the experiment. Keep these diagnostics distinct from the numerical
heat and from the two convergence verdicts.
