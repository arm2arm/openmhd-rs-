# Time discretization of the expanding Alfvén mode

This registration covers an analytic reduction of the six waveforms
and the homogeneous control in the [fixed-width archive](followup/provenance.json).
The [failed refinement](RESULTS.md) and [guide arithmetic comparison](HARMONIC.md)
stand. The question is whether the small magnetic amplitude error at
N = 16 and 32 intervals is consistent with cancellation between the
time discretization and the remaining error. Use no new MHD trajectories,
fitted coefficients or changes to the original gates.

## Independent maps

Use the [original experiment](PROTOCOL.md) in binary64, including its
independent source convention. Set q_y = Q sin(2πx), Bc_y = F cos(2πx),
Ω = 2π Bc_x = π/2 and y = ln(a/a₀). In the Einstein–de Sitter
background with H₀ = 1, dτ/dy = 1/√a. The continuum mode equations give

    dQ/dτ = −a Ω F              dF/dτ = Ω Q.

In these variables the isolated source keeps Q and F fixed. Start
all references at a₀ = 1/4 with (Q,F) = (10⁻⁵ sinc(π/N), 0), using
sinc(z) = sin(z)/z for the exact cell-average window. C denotes the
continuum endpoint at a = 5/16 from the independent complex roots in
[check.py](check.py).

Use each archived pair of consecutive scale factors a and b. Compute
the exact drift duration h and midpoint scale m. Compare h with the
difference of the two reported cumulative times. The absolute bound
2 × 10⁻¹³ follows from the original 10⁻¹³ bound on each endpoint.

    h = 2 (1/√a − 1/√b)          m = [2/(1/√a + 1/√b)]²
    θ = Ω √m h

Compose two separate maps on this clock. Each uses exact spatial
derivatives of the fundamental. First propagate the frozen operator
exactly by rotation in (Q, √m F), obtaining endpoint R.

    Q′ = cos(θ) Q − √m sin(θ) F
    F′ = cos(θ) F + sin(θ) Q / √m

Then use a separate sequence starting from the same initial amplitudes
with the [coupled step's](../../../crates/cosmology/tests/magnetic_expansion.rs)
Heun stability polynomial. Since the square of the frozen operator
is −m Ω² I, its endpoint H follows from

    Q′ = (1 − θ²/2) Q − m Ω h F
    F′ = (1 − θ²/2) F + Ω h Q.

## Signed error and controls

For each field let M be the measured amplitude projected on the exact
fundamental using all cell samples. Normalize every contribution by C
for that field. The [reader](time_split.py) reports

    measured       = (M − C)/C
    freeze         = (R − C)/C
    heun_increment = (H − R)/C
    time           = (H − C)/C
    remaining      = (M − H)/C.

The signed terms add before taking norms. Retain the quarter-wave
coefficient and the relative RMS outside both fundamental components.
The full relative distance from H is the hypotenuse of these two
quantities and the signed remainder. Combine both fields in quadrature
for the remaining joint distance. Report |measured| divided by
|time| + |remaining|, or null if both terms vanish. A value near zero
with opposing terms indicates cancellation in the signed fundamental.
It need not imply small errors in other modes.

Compare signed changes in measured, time and remaining terms. In each
pair subtract the second listed case from the first.

| Comparison | First (N × side², intervals) | Second |
| --- | --- | --- |
| Clock at N = 16 | 16 × 4², 32 | 16 × 4², 64 |
| Clock at N = 32 | 32 × 8², 64 | 32 × 8², 128 |
| Width at N = 32 | 32 × 4², 64 | 32 × 8², 64 |
| Resolution at width 1/4 | 16 × 4², 64 | 32 × 8², 64 |

A small change in the remainder compared with the predicted clock
change would support a cancellation interpretation. A large change
would require investigating how the discrete operators and time step
interact. At equal clocks the normalized time contribution must agree
within 10⁻¹³ across the different meshes. Require the signed sum and
the reconstructed measured RMS to agree with the archived waveform
reduction within 10⁻¹³. These are arithmetic checks. The remainder
includes spatial discretization, its interaction with time stepping,
nonlinear response and roundoff. Two clocks per mesh cannot establish
a temporal order or a spatial plateau.

## Execution

Use one CPU and thread, 1 GiB and five minutes per REANA job with
Python 3.9 or later and the standard library. Run each of the four
[analytic controls](test_time_split.py) independently and concurrently
from this directory, substituting the method name for METHOD.

    python3 -B test_time_split.py TimeSplit.METHOD -v

Require all four controls to pass with absolute discrepancies below
10⁻¹³. `test_eds_clock` checks the midpoint, duration and invalid
intervals. `test_frozen_rotation` checks a quarter turn and its energy
invariant. `test_heun_stages` uses explicit predictor and corrector
stages in B*. `test_mode_decomposition` compares a synthetic cancellation
with the full sample vectors, including a quarter-wave and offset.

After success run one reduction and preserve its JSON, logs and receipts.

    python3 -B time_split.py followup

The reader requires the recorded successful jobs and binary identities
from `0533583002`, verifies log digests and applies the [original
width review](width.py). It requires the individual and clock checks
to pass and the historical ladder and width verdicts to remain
`[true, false]` and `[false, true]`. Successful reduction reproduces
the failed conditions. It cannot release a larger calculation.

## Results on 27 December 2026 UTC

All four controls and the [waveform reduction](time-split/measurement.txt)
passed their arithmetic checks on REANA at `d33428a42a`
([receipts](time-split/provenance.json)). At N = 16 with 32 intervals,
the time contribution almost exactly cancels the remainder of the
magnetic fundamental. The observed signed error is just 0.123% of
the sum of their magnitudes. The last column includes the velocity,
quadrature and higher-mode terms as well as the field.

| N × transverse cells, intervals | Measured field | Time | Remainder | Remaining joint distance |
| --- | ---: | ---: | ---: | ---: |
| 8 × 4², 16 | −3.1980e−4 | +7.7217e−5 | −3.9702e−4 | 4.2813e−4 |
| 16 × 4², 32 | +4.7427e−8 | +1.9249e−5 | −1.9201e−5 | 1.9246e−5 |
| 16 × 4², 64 | −1.4391e−5 | +4.8052e−6 | −1.9196e−5 | 1.9240e−5 |
| 32 × 4², 64 | −1.7888e−5 | +4.8052e−6 | −2.2693e−5 | 2.2745e−5 |
| 32 × 8², 64 | +8.6960e−7 | +4.8052e−6 | −3.9356e−6 | 3.9454e−6 |
| 32 × 8², 128 | −2.7346e−6 | +1.2004e−6 | −3.9350e−6 | 3.9445e−6 |

Halving the step at N = 16 changes the time contribution by
1.4444 × 10⁻⁵ and the remainder by only 5.63 × 10⁻⁹ in magnitude.
At N = 32 with 64 intervals the two transverse widths have identical
normalized time contributions. Increasing the width from 1/8 to 1/4
changes the signed magnetic remainder by +1.876 × 10⁻⁵. Both clock
cancellation and transverse size therefore matter for interpreting
the original refinement failure. The original and fixed-width
verdicts stand. The remaining distance includes interaction with the
time step and cannot establish spatial convergence by itself.
