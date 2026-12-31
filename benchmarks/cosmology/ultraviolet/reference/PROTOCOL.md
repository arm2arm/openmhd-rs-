# An independent public check of an evolving UV source

Frozen 30 December 2026 on base `8085ec104` before running cases
for [#546](https://github.com/arm2arm/openmhd-rs-/issues/546). Keep
all earlier [source limits](../../../../docs/galaxy/COOLING_RATES_SPEC.md)
and [G3 measurements](../../../g3/one-zone/README.md). This is a new
public test history. No private file, real UV table or prior radiation
excerpts enter the package.

## Clocks and radiation

Use q = log₁₀(1 + z) = −log₁₀(a). The agreed public
`stars-test-uv` fixture has q = 0, 0.25, 0.50, 0.75, 1
with amplitudes 0.1, 1, 4, 1, 0.00001 on a fixed synthetic
six-component spectrum. Compare with `stars-zero-uv`. Interpolate
in the logarithm of each component against q. The extension
is explicitly dark at a ≤ 0.1, including a step ending there.
Use the right endpoint at later times, no added heat pulse and
a signed evolving microwave background in both cases. The
physical tables in the literature do not define this fixture.

Test stepping directly from z = 63 to the switch and then to
a = 1 with the production limiter and max_dex = 0.01.
Require forward progress, all knots reached, darkness up to
and including the switch, positive photoionization and
photoheating after it, and finite outputs. Bound Δq by 0.005
and each change of log₁₀ rate by 0.01 after the switch, with
2 × 10⁻¹³ allowance for roundoff. For the very first lit
interval use the synthetic limiting value on the lit side.
Compare interpolated synthetic components against the analytic
amplitude to 10⁻¹² relative. Retain normalized errors only.
Require an error on nonpositive scale factors, future times or
nonfinite inputs, distinguish the two model identities and
distinguish changes in the refinement bound.

## Physical time and cell

Use one kg of stationary ordinary primordial gas in a fixed
physical volume, no transport, stars, clouds, gravity or metals.
Set hydrogen nuclei to 10⁻⁶ cm⁻³, X = 0.76, Y = 0.24,
γ = 5/3 and the initial temperature to 20,000 K at q = 1.25.
The mass and temperature follow the earlier ordinary UV test.
Redshift sets the radiation and elapsed time. The gas does not
expand in this source-only check. For a flat matter plus Λ clock
take Ωₘ = 0.3, ΩΛ = 0.7 and H₀ = 70 km s⁻¹ Mpc⁻¹ with
1 Mpc = 3.0856775814913673 × 10²² m. Form elapsed seconds from

    t(a) = 2 asinh(√(ΩΛ/Ωₘ) a^(3/2)) / (3 H₀ √ΩΛ).

Evaluate the independent ODE in increasing s = 1.25 − q, using
dt/ds = ln(10)/H(a). For u in J/kg use

    du/dt = (photoheating − atomic cooling − signed CMB loss) / ρ.

Include all ten adopted atomic channels, with the negative
dielectronic exponent. Impose H and He equilibrium, charge
neutrality and the ideal-gas caloric relation at each evaluation.
The independent solver eliminates temperature using u and solves
directly for electrons per hydrogen nucleus. The integrator is
classical fourth-order Runge–Kutta, restarted on each quarter
in q. Use the one-sided lit derivative on the first lit segment
and the dark state when reporting the switch. Validate the
reference at 2,048 and 4,096 steps per quarter, independently
for each history. Keep the finer run. Require agreement within
10⁻⁸ on all reported states and integrated channels.

The Rust trajectories use the actual `Interstellar::advance`
with `Primordial` and the public radiation model. Integrate
512, 1,024, 2,048, 4,096 and 8,192 steps **per quarter**.
Require each requested interval to meet the production limit
to 2 × 10⁻¹³ in q. No change of density or mass and no
cloud or star transition is permitted. Require one accepted
backward Euler step per radiation interval for an unambiguous
endpoint ledger. Report every 1/32 in q, including the initial
state and all knots, yielding 41 common observations.

## Error limits

* At each observation, normalize specific energy and temperature
  errors by the corresponding positive reference value. Use
  absolute errors for each H or He fraction (normalized by its
  own nucleus abundance) and for electrons per H. Compare the
  three cumulative energy terms to the initial specific energy
  or the absolute value of the reference integral, whichever
  is larger. Take the maximum across all observations.
* Compare the Rust state and channel errors to the finer reference.
  Require both maxima ≤ 10⁻³ at the finest spacing and a fitted
  slope ≥ 0.9 on the three finest levels for each maximum.
  Report a component with exact zero error without a slope.
  The two histories must agree exactly through the switch,
  then show a positive integrated photoheat only on the lit run.
* Require nuclear and charge errors ≤ 10⁻¹², finite nonnegative
  species, positive temperature and specific energy, and no
  negative atomic cooling or photoheating. Compare the reported
  species at each measured u to an independent instantaneous
  calculation within 10⁻¹⁰ in the same units. Reconcile the Rust
  source transfers separately with the three endpoint channels
  and require all cumulative energy residuals ≤ 10⁻¹⁰, scaled by
  initial energy or absolute integrated throughput, the larger.
  Check signed CMB exchange for a cold, lit, 10 K probe at
  q = 0.5 and for the hot trajectory.

## Fixed and recalibrated dense thresholds

Use the ionized 10⁴ K energy convention and original thermal
parameters, without winds. Keep the zero-UV z = 0 threshold
as a named fixed eligibility rule. Independently solve the
full net-loss equation at the actual hot density for that
reference and for the synthetic history at each q = j/8,
j = 0,…,8. Use a bracket of 10⁻⁸ to 10⁴ H cm⁻³, with the
production scan as a distinct check. Compare the resulting
densities, equilibrium cold fractions and mean energies on
the fixed and recalibrated gates to 10⁻⁹ (absolute for
fractions, relative otherwise). Require the recalibrated
specific energy to join its target within 10⁻⁸. Report the
same residual against 10⁻⁸ at the fixed gate without requiring
a new calibration to leave that gate continuous. Keep every
miss. Report the actual ionization-equilibrium energy of 10⁴ K
gas separately from the assumed ionized target. No root
uniqueness beyond the scanned model is claimed.

## Release sequence

Only REANA executes controls, builds, integrations, reductions
and plots. Submit independent cases in separate concurrent
workflows. Use raw input chunks with digests, pinned Linux
toolchain, format check, Clippy and release compilation before
the binary probes. Use four CPUs and 16 GiB for compilation
(3,600 s) and one CPU, one thread and 3 GiB apiece for all
other jobs (900 s). First check the Python charge and units,
clock and reader controls and separately verify the Rust
limiter and cold probe. Only after the corresponding controls
pass run each reference refinement, each Rust trajectory and
each dense epoch in its own job. Block joint scoring on a failed
prerequisite. Preserve failure evidence, with no fitting,
threshold revision or automatic publication of inputs.

### Additional CMB sign control, before any execution

The 10 K probe at q = 0.5 is still warmer than the CMB. Keep
that cooling case and add a separate 10 K observation at q = 0.75
to check heating. Require both signs and agreement with the
independent specific CMB exchange within 10⁻¹² relative.
