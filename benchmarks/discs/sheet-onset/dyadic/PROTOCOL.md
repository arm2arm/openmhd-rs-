# Does a shorter accepted step recover the interrupted sheet histories?

Registered 27 December 2026 UTC. This is a new clock comparison.
The four [fixed-step failures](../RESULTS.md) and their measured
[second-stage rates](../limits/RESULTS.md) remain on record.
Use the same [six seeds and physical checks](../PROTOCOL.md), in
binary64 on the 128² sliding periodic lattice with unit depth, side 8,
Ω = 1, S = 1.5, G = 0.2, β = 20, ν = 0.001 and conductivity 0.06.
Keep zero field, ideal gas γ = 2 or 5/3, and the same gravity,
regularization, contact flux, cooling halves and SSPRK stages.

## Clock and comparisons

For each seed start once at Δt = 1/256 and once at 1/512. Represent
accepted times by integer multiples of 2⁻¹⁶. Halve the step only
when the solver rejects transport or the combined face CFL at an
actual trial stage. Require byte-identical native checkpoints across
each rejection. Retry from the last accepted state and keep the new
ceiling for the rest of the trajectory. Stop on any other error or
if a further halving would cross 2⁻¹⁶. Never add a pressure floor.
Only accepted steps contribute to time and blend work, with actual
weights Δt(1,1,4)/6.

Record each attempt and every evaluated stage. Independently check
the [conductance and diffusion formulas](../limits/PROTOCOL.md)
at the exact stage times using the measured density extrema.
Compare within 10⁻¹¹ times max(1, |reference|). Require matching
classifications with the reported and rebuilt rates, each cost over
10⁻¹³ from 0.9. Test transport first, then transport plus the maximum
incident signal sum per volume. Check failure at the first violating
stage, including identical rollback hashes for repeated rejections.
Report both the maximum accepted combined rate and the largest
accepted cost. They need not occur at the same stage.

Both starts must reproduce the archived initial samples. For 1/256
compare every archived sample column through the last common
fixed-step output with the same scaled tolerance. Require no
axisymmetric rejection through 6. Require the original first face
rejections at stage 2, γ = 2 lead/phase steps 1083/1082 and γ = 5/3
steps 1158/1159. Keep the 1/512 histories independent. Report absolute
changes in Q, both α measures and transport for each window. Two
starting caps may later produce the same step. These differences
alone cannot establish time convergence.

## Decision and execution

Apply all original sample, conservation, gravity, blend work,
checkpoint, direct Fourier and window checks without altering their
limits. Sample every 1/16 at the real accepted step count. In every
unit window, six-unit segment and six-unit prefix require positive
cooling rate C, |⟨p⟩/[(γ−1)βC] − 1| < 0.001 and
|ΔE/Δt + C − S⟨T⟩|/C < 0.1. Preserve every failed window.
Recompute from the seed at each endpoint and require byte-identical
shorter histories including attempts, samples, cells and checkpoint
hashes, apart from the run header and final completion marker.

First reproduce the archived decisions from this directory.

```sh
python3 -B ../failure.py | cmp - ../through-6.json
python3 -B ../limits/limits.py ../limits/rows | cmp - ../limits/results.json
```

Use a locked offline Linux release with LTO off and 16 codegen units.
Require formatting and strict Clippy. Run every library test in
`shearing::contact_tests` and `shearing::transport::tests`, every
sheet-onset example test and every method of Dyadic individually.
Use `./solver TEST --exact --nocapture` for Rust and
`python3 -B test_dyadic.py Dyadic.test_NAME -v` for Python, staging
dyadic.py, ../onset.py, ../limits/limits.py and ../../sheet-cooled/check.py
together with the test. Require all controls before evolution.

Run all ready cases concurrently, one REANA workflow per case with
one CPU, one Rayon and BLAS/OpenMP thread, 2 GiB for Rust or 1 GiB
for Python. Use `timeout 5400 ./solver dyadic NAME MODE CAP END`
for g2 and g53, axis, lead and phase, CAP 256 and 512, END 6 then
12 then 18. Retain the receipts, hashes and compressed output.
Use `python3 -B dyadic.py rows --through END` to check the archive.
Require all twelve numerical and archive verdicts at each shorter
endpoint before launching the next group. At 18 require the original
transport screen in both late windows for every wave at both caps.
No result here can establish saturation. The longest endpoint is
0.9 cooling times and lacks spatial and box-width controls.

### Before the first solver run

The first five reader controls used the Python files at `ee15ac5d41`.
They are unchanged. During code review the Rust observer was extended
to write each rejection before the next retry, including exhaustion and
any terminal error. Record all stages that reached a stability check.
An error before the first check has zero such stages. Nonfinite
allowances are terminal. An observer write failure stops the step.
The added regression covers exhaustion, hard failure and failed output.
A missing or partial terminal record cannot support a pass.
