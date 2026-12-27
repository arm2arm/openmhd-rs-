# Which powers account for the late radial energy failures?

Registered 27 December 2026 UTC after the [extended comparison](../RESULTS.md)
and before the new observer runs. In 22 radial windows per fine
sampling rate, the difference between measured energy change plus
cooling and the sampled shear work exceeded 10% of cooling. Separate
the numerical contributions. This diagnostic repeats the four
affected histories with the same physical operator and duration.
Keep all failures. Do not extend the duration, recalibrate a sensor,
adjust the stresses or infer saturation from closing an identity.

## Histories

Use both radial seeds (γ = 2 and 5/3), both initial step limits
(1/256 and 1/512) and the [existing 18-unit protocol](../PROTOCOL.md).
Keep 128² cells, side 8, unit depth, Ω = 1, shear S = 1.5, G = 0.2,
zero softening, β = 20, ν = 0.001, thermal conductivity 0.06 and
zero magnetic field. Keep the sliding periodic boundaries, earlier
trace-based face sensor, global dyadic clock, thermal records, rollback
and native checkpoint checks. The two clocks can coincide. All
measurements use binary64 and energy per sheet area in code units.

Compare each observed physical trajectory to the corresponding
original trajectory, including the attempts, thermal and stress
samples, all saved cells and the 6, 12 and 18 endpoints. Check
the original release digests and its failures. Verify identities
and native checkpoint validity within each build. Only executable
and build-specific checkpoint identifiers may differ between builds.
Require the earlier numerical decisions to recur without exception.

## Measurements

Reuse the [stage power conventions](../../../sheet-balance/STAGES.md).
For every accepted step weight each observed rate by dt times
(1,1,4)/6 in solver order. Discard rejected attempts. Record one
WORK row per unit, with the inclusive accepted-step indices and
15 integrated powers, in this order.

* Reynolds power R, advective trace power A and pressure trace P
* High-order Riemann power H, applied face power F and its seam subtotal
* Viscous power V, independent cell estimate Vc and gravity power Gs
* Seam, orbit, gravitational work W, background work B, lab rate and
  peculiar rate

Also record maxima over all accepted stages of the absolute errors
in lab = seam + orbit + W, peculiar = F + V + W − B and V = Vc.
Keep the changes in the solver's cumulative shear work from gravity,
seam, orbit, gravitational work, background work and the lab gas
energy at both boundaries. Compare the integrated rates with these
changes, the original checkpoint lab energies, gravity balance,
peculiar gas energy plus cooling and cumulative blend work. Use
the same absolute 10⁻¹¹ per area tolerance as the earlier stage
audit. These are integrated comparisons with native maxima. The
raw per-face values and individual stage histories are not saved.

For each of the 18 units, disjoint six-unit segments and nonduplicate
six-unit prefixes, reconstruct the original decision at each of
16, 32 and 64 subdivisions per unit. For E including potential,
decompose the signed energy residual before dividing by the positive
cooling increment. Use trapezoidal powers Rs, Vs and Gs_sample from
the selected samples. Sum rates with the weights above, over the
same interval. The eight signed contributions are

    A − R, P, H − A − P, F − H,
    R − Rs, V − Vs, Gs − Gs_sample, Δgravity_balance.

Require the sum to reproduce the original unnormalized residual
to 10⁻¹¹ per area. Keep all signs, failed windows and pressure checks
at the original limits. In particular keep the absolute normalized
energy criterion < 0.1. A successful accounting result must preserve
the failed physical decision.

## Execution

Use one locked Linux release, offline, with LTO off and 16 codegen
units. Require formatting and strict Clippy. Run every Rust example
control and each Python Stages method in its own REANA workflow with
one CPU and thread, including BLAS, OpenMP, Rayon and the test harness.
Use 1 GiB for Python and 2 GiB for Rust. Stage stages.py and
test_stages.py together. After controls and the previous archive
replay pass, submit the four diagnostic histories concurrently.
Keep every receipt, failure and raw output, using lossless gzip
for the histories. Use GAS in g2, g53 and CAP in 256, 512.

~~~sh
./solver TEST --exact --nocapture
python3 -B test_stages.py Stages.test_NAME -v
timeout 5400 ./solver stage-work GAS axis CAP 18
python3 -B stages.py rows
~~~
