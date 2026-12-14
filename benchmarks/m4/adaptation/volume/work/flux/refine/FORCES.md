# A separate prediction for the two initial forces

[Wave design](PLAN.md) · [Particle sampling](SAMPLING.md) · [Checks on native forces](test_forces.py)

This diagnostic was derived after the first series. It explains why
refining the particle mesh can improve the acceleration of gas and
still leave substantial error in the opposite direction. It does
not change any acceptance threshold.

## Gas response

Write n for the number of gas cells per side, m for the force nodes,
x = π/m, y = π/n, s = sin(y)/y and T(k) = x cot(kx). At alignment,
integrating a nodal sinusoid of frequency k with linear interpolation
over one gas cell multiplies its value at the cell center by

    sin(ky) cot(kx) / (m/n).

This follows by summing the endpoints with half weight and all
interior knots with unit weight. For the particle fundamental, the
spectral gas force in the cell centered at angle θ is
−0.5 s G₁ sin(θ). The gas self field is orthogonal to this sine.

We also need the gas response to a hypothetical particle cosine at
q = 3 on the coarse gas mesh. On that mesh sin(3θ) = sin(θ) and
cos(3θ) = −cos(θ). For q = 1 or 3 the spectral response is

    Gq = T(q)/q + T(8−q)/(8−q).

The second term occurs **only for m = 16** in this and the following
formula. It is the image of the mode on the finer force grid. The
force derivative is taken before averaging over the gas volume.

For the other two forces take a centered difference after averaging
the potential. Define D = sin(2y)/(2y) for constant interpolation.
Multiply D by 1 + sin²(y) for linear interpolation. Then

    Gq = σq D [T(q)/q² − T(8−q)/(8−q)²],

where σ₁ = 1 and σ₃ = −1. The sign of the image changes because the
centered difference acts on the sampled cosine.

## Particle reaction

The particle acceleration from the gas at angle θ is

    0.24 [B₁ cos(θ) + B₃ cos(3θ)].

At the eight particle nodes a gas sine on four cells permits both
cosines after deposition. With eight gas cells only the fundamental
survives. To find each coefficient, enforce reciprocal impulse with
the corresponding particle mass perturbation 0.25 cos(qθ). The
gas perturbation is 0.12 s sin(θ) and the response to that particle
source is −0.5 s Gq sin(θ). The mean squared sine and cosine are
both 1/2. This gives B₁ = s² G₁ and, only for n = 4, B₃ = s² G₃.
The relative RMS errors are |1 − G₁| for gas and
√((1 − B₁)² + B₃²) for particles.

For the **spectral** rule the predictions in percent are

| Gas side | Force side | Gas error | Particle fundamental deficit | Third harmonic | Particle error |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | 8 | 5.194 | 23.153 | 4.395 | 23.567 |
| 4 | 16 | 0.730 | 19.535 | 10.067 | 21.976 |
| 8 | 8 | 5.194 | 9.968 | 0 | 9.968 |
| 8 | 16 | 0.730 | 5.730 | 0 | 5.730 |

At n = 4 the third harmonic grows even as the RMS error falls.
There is also a cancellation in the gas force. The spectral error
would be 1.288% with a smooth source sampled directly at all 16
force nodes. The extra mode at k = 7 partly offsets it.

The [test](test_forces.py) projects the opening gas accelerations
onto the cell sine, subtracts the recorded particle self field and
checks the predicted reaction at each particle. It checks both RMS
errors for every rule at 1e−12 absolute tolerance. The predictions
apply only at the initial alignment, before the first kick.
