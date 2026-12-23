# Advective gauge and mean field over full periods on deforming cells

Registered 22 December 2026, before any run of this check.

The open M2 item asks for the evolving gauge and the mean field on moving
cells. Earlier records replayed windows of the 8³ waves with the older
limited profile and stopped before a full period. They did not cover the
profile now used for C02. The rate replay also refused its correction.

## Cases

Displaced 8³, 16³ and 32³ cells, `sampled` deformation, compact metric curl,
`CompactCellAverages` and `MeshScaledResidualOnePass`, 2N macro intervals of
eight steps, one full period. Both waves run in two frames.

- `rest`: the deforming family of the C02 ladder. Here v_ref × B₀ is zero.
- `boosted`: the mesh also translates at (2, −1, 0.5) through the fluid. The
  run uses the frame of that translation, so the fluid and v_ref carry the
  opposite boost and v_ref × B₀ is not zero.

Each case starts from two potentials. `0` is the ladder's initial state. `1`
adds ∇χ at every centroid before the same initial projection, with

χ ∝ sin 2π(x+y) + ½ cos 2π(y−z) − ¼ sin 2π(x+2z).

The RMS of ∇χ equals the amplitude of the physical wave potential,
0.1/(2π√14). The gas and target field are unchanged.

## 1. Stage replay, 8³ and 16³, every step

`check.py` reads the states of all three stages and rebuilds in NumPy:

- the auxiliary origin, velocity and Jacobian from a cubic B-spline on 4³ nodes;
- ∇φ and div A by an SVD quadratic fit on the periodic support of 2.5 widths;
- the guide term ∇φ + (u − v_ref) × B₀ and the distortion −(∇u)ᵀA;
- the predictor and Heun values of A and φ.

It reuses the recorded electromotive, donor transport and screened terms.
Those are not independently checked here.

| Quantity | Largest absolute error |
| --- | ---: |
| Velocity, guide, distortion, total raw rate, A, φ | 2e-13 |
| Jacobian | 2e-12 |
| Auxiliary origin, modulo the box | 1e-12 |
| Constant offset against t v_ref × B₀, relative to its final size | 1e-12 |

These controls must each exceed ten times the limit at every stage where
the omitted term exists: no ∇φ, reversed distortion, transposed Jacobian,
no v_ref (boosted only), no div A and no damping. φ is zero at the first
opening stage, so controls on φ start after the first step.

## 2. Mean field, all sizes

The volume mean of B, computed from the stored cells, stays within 1e-9 of
B₀ in units of the model's field scale at every recorded predictor and
corrector. The 32³ runs use the stage reports.

## 3. Change of gauge, 8³ to 32³

At the end of the period compare B between starts `0` and `1` on the same
cells, as a volume-weighted L1 norm divided by 0.1. The discrete curl of a
sampled gradient is not zero, so the difference must converge.

- Observed order from 16³ to 32³ at least 1.8, for each wave and frame.
- Difference at 32³ at most 2%.
- The 8³ value is reported and has no limit.

The two potentials must still differ at the end. Otherwise the comparison
would be empty. The difference in A is reported beside each result.

## Reading the result

All three parts have to pass for the item to close. A failed limit stays
failed in the record. The volume, solve, positivity and gas budget limits of
the ladder apply to every run. The check says nothing about the wave's own
error, which C02 covers.
