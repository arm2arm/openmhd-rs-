# Gas work and the reflected closing impulse

**Refining the clock barely changes the discrepancy between gas work
and the kinetic energy of the nominal kicks.** With limited linear
reconstruction at 16³, going from 8 to 64 intervals reduces the
time-centering term by a factor of 64. The sum of absolute work
discrepancies changes from 270.855 to 270.814 parts per million of the
initial thermal energy. The reflected correction changes 3.75% of the
nominal closing impulse in the same absolute-sum norm.

This is a retrospective decomposition of the [refinement](../refinement/README.md)
and [finer clocks](../tail/README.md), measured on 27 December 2026.
The original linear clock failure and the separate finer-clock pass
stand. No new trajectory or physical qualification follows.

## Measurements

All rows start at a = 0.25 and end at 0.2511959383373448. The first
table uses eight intervals on each grid. The four energy columns
after N sum **absolute values over planes and intervals**, in ppm of
the grid's initial thermal energy. The three components can cancel
within a plane. Take the absolute value of their signed sum to obtain
the contribution to the mismatch. The impulse column gives
Σ|δI| / Σ|I₁| for the closing kick. H is the separate heat gain from
the scaled viscous exchange, also in ppm.

| Method | N | Transport | Curvature | Centering | Mismatch | Impulse change | H |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Drift | 16 | 1106.192 | 522.498 | 0.001890 | 799.326 | 9.237% | 524.580 |
| Drift | 32 | 276.915 | 143.826 | 0.001946 | 265.793 | 3.416% | 118.465 |
| Drift | 64 | 57.119 | 36.991 | 0.001942 | 61.461 | 1.252% | 16.309 |
| Limited linear | 16 | 685.398 | 590.058 | 0.002077 | 270.855 | 3.745% | 34.207 |
| Limited linear | 32 | 209.153 | 146.465 | 0.001924 | 206.600 | 3.056% | 14.129 |
| Limited linear | 64 | 49.207 | 37.078 | 0.001936 | 51.413 | 1.118% | 1.657 |

At fixed N = 16 the spatial terms persist as the time step falls.
The signed total retains the sign of the net change in kinetic energy
needed to bring the two nominal kicks into agreement with face work.

| Method | Intervals | Transport | Curvature | Centering | Mismatch | Signed total | Impulse change |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Drift | 8 | 1106.192 | 522.498 | 0.001890 | 799.326 | −543.738 | 9.237% |
| Drift | 16 | 1106.354 | 522.505 | 0.000472 | 799.494 | −543.857 | 9.241% |
| Drift | 32 | 1106.433 | 522.508 | 0.000118 | 799.577 | −543.915 | 9.243% |
| Drift | 64 | 1106.472 | 522.510 | 0.000029 | 799.618 | −543.944 | 9.244% |
| Limited linear | 8 | 685.398 | 590.058 | 0.002077 | 270.855 | +123.023 | 3.745% |
| Limited linear | 16 | 685.383 | 590.063 | 0.000519 | 270.831 | +123.053 | 3.746% |
| Limited linear | 32 | 685.376 | 590.065 | 0.000130 | 270.820 | +123.068 | 3.747% |
| Limited linear | 64 | 685.372 | 590.067 | 0.000032 | 270.814 | +123.076 | 3.747% |

For the last row the signed transport, curvature and centering sums
are −387.810409, +510.886234 and +0.000021 ppm. The accepted face
work is 24203.889411 ppm and the nominal kicks would add 24080.813565
ppm. The correction supplies the difference through kinetic energy.
Across all histories the largest sum of absolute residuals after that
correction is below 1.23 × 10⁻⁸ ppm. The maximum error in the algebraic
split itself is below 5.85 × 10⁻²³ in code energy units per plane and
interval.

## Definitions and derivation

Use the [crossing units](../../CROSSING.md), a periodic unit cube,
Einstein–de Sitter expansion, G = H₀ = 1, 16% gas, zero magnetic field,
γ = 5/3 and binary64 arithmetic. The gas grid is fixed. Each plane
has unit area and width h = 1/N. The [integrated layers](../../slurm/INFALL.md)
use ε = 1/16 and the same gravity for both species. The mass and
momentum below are integrated over an entire gas plane.

Let a and b denote endpoints, Δτ the supercomoving hydro interval and
F₋, F₊ the **accepted integrated masses** through the left and right
faces, both positive toward increasing x, including at the seam.
Thus Δm = F₋ − F₊. For either face or the cell volume take the
potential average (a φ₀ + b φ₁)/2. Denote the two face values by
Ψ₋, Ψ₊ and the volume value by Φ. The averaged acceleration is
A = (a g₀ + b g₁)/2 = (Ψ₋ − Ψ₊)/h. The [accepted gas work](../../../../../crates/cosmology/examples/coupled/budget.rs)
is

    W = F₋ (Ψ₋ − Φ) + F₊ (Φ − Ψ₊).

Indices 0 and 1 on conserved states refer to START and AFTER, just
before the opening and closing kicks. AFTER already includes the
hydro step and scaled exchange. For each of these states use its own
mass m and momentum J. Multiply m g by the corresponding recorded
kick interval to obtain the **nominal** impulse I. Define

    P₀ = J₀ + I₀/2,       P₁ = J₁ + I₁/2,       P̄ = (P₀ + P₁)/2
    K = I₀ P₀/m₀ + I₁ P₁/m₁.

K is the combined kinetic energy increment of the two nominal kicks.
Expanding W as in the [original local budget](../../slurm/HEAT.md#identify-the-local-loss)
and adding and subtracting Δτ A P̄ gives the identity

    transport  = A [h(F₋ + F₊)/2 − Δτ P̄]
    curvature  = (F₋ − F₊) [(Ψ₋ + Ψ₊)/2 − Φ]
    centering  = Δτ A P̄ − K
    W − K      = transport + curvature + centering.

Transport compares the momentum inferred from the two face mass
transfers with the mean of the two kick-midpoint momenta. It includes
spatial sampling, reconstruction and any temporal mismatch of those
two measurements. Curvature measures how face and volume potential
averages differ. Centering is the remainder of this specific time
quadrature. The split does not isolate all temporal error in the
evolving states.

The [reflected closing impulse](../../../../../crates/cosmology/examples/coupled/paired.rs)
changes I₁ by δI. Its added kinetic energy is
δI (J₁ + I₁ + δI/2)/m₁. The residual after correction subtracts this
energy from W − K. The comparison holds the accepted fluid update
fixed. Later starting states already include earlier corrections.
An evolution with nominal impulses throughout would have different
states. The reflected correction is nonlocal, and agreement after
applying it cannot establish a local three-dimensional force law.

Even in smooth flow the rate of gravitational work on a resolved
velocity can differ from the rate integrated over a cell by
a m Covₘ(q,g), using mass-weighted velocity q and acceleration g.
That signed covariance contributes to unresolved kinetic energy.
The present split does not measure it independently. A comparison
with integrated force and power at the smooth initial state would
help distinguish this effect from discretization error. Refinement
here changes both gas and particle sampling. These short histories
do not resolve pre-fold heating or a shock.

## Reproduction

From this directory, using Python 3.9 or later and the standard library,
run the read-only reduction with

```sh
python3 -B split.py > measured.json
cmp measured.json results.json
```

[The reader](split.py) pins both original provenance files and the
[Linux audit](../refinement/linux-audit.txt) and [tail report](../tail/results.json).
It checks the exact raw inventory, invocation, successful status, solver
digest and both stream hashes for every recorded run. Two repeated
pairs must be byte-identical. The 32 runs therefore give 30 distinct
trajectories, 314 intervals and 6,944 plane updates. Missing data or
inconsistent receipts stop the reduction before JSON output.

The reader repeats the [common field and exchange checks](../check_common.py)
with [portable power verification](../refinement.py). It independently
recovers initial thermal energy from the stored conserved variables,
the CSV pressures and the analytic mass-label integrals at common K₀.
These must agree with the archived value to less than 10⁻¹⁴ absolute
and 10⁻¹⁰ relative. The respective normalizations at N = 16, 32, 64
are 6.33646582305 × 10⁻⁶, 6.36875287236 × 10⁻⁶ and
6.37597185433 × 10⁻⁶. No unresolved kinetic variance is included.
The code checks the potential gradient within 10⁻¹⁰ and each mass,
work, impulse and split identity within 10⁻¹⁴ in code units. The
[full JSON](results.json) reports signed and absolute sums separately,
along with raw impulse norms and source hashes. Allow roundoff in the
last digits across math libraries.

All five [synthetic controls](test_split.py) passed separately on
[REANA](controls/provenance.json) at `ce10007569`. They require only
the test file and `split.py`. Run each method of `SourceSplit` separately on REANA with
one CPU and 1 GiB, for example
`python3 -B test_split.py SourceSplit.test_identity -v`.
