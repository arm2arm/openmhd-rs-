# Comparison method

This is a retrospective analysis of published results and archived runs.
The local outcomes are already known. The following choices precede the
new reduction. There are no new evolutions, fitted constants or acceptance
criteria. Use the existing windows, including the early failures.

## Archive

Check the [SHA-256 inventory](inputs.sha256) against the original bytes,
including gzip headers. Paths are relative to `benchmarks/discs`. Use the
[gas histories](../gravitoturbulence/rows/) for A, B and C and the
[dust histories](../dust-layers/rows/) for E, F, D, G and W. The longer
D includes its first 100/Ω. Each history has one sample every 0.1/Ω
from zero through the stated endpoint. Keep the last of consecutive
restart duplicates after checking that physical columns agree. Compute
time means by trapezoidal integration over both endpoints.

* Use Ωt = 50–100 for A, B and C. Also use 100–200 for A and
  100–300 for C per the [gas protocol](../gravitoturbulence/PROTOCOL.md).
* Use Ωt = 100–200 for E, F, D and G and 50–100 for D and W per the
  [layer protocol](../dust-layers/PROTOCOL.md). Use its [stored profile
  measurements](../dust-layers/layers.tsv) with the matching run and window.
  These aggregate 51 or 26 snapshots at spacing 2/Ω. Full snapshot series
  are unavailable.

## Gas

The [simulation diagnostics](../../../crates/galaxy-sim/examples/disc.rs)
save gas column mass Σ, the mass-weighted mean of √(P/ρ) as `sound`,
and volume integrals per horizontal area of pressure p, Reynolds stress R
and gravitational stress G. The gas runs have Ω = 1, π times the
gravitational constant = 1, γ = 5/3 and q = 3/2. For each row use
[Riols et al. 2017, §2.1](https://arxiv.org/pdf/1706.06537#page=2) and
[§2.5.1, Eqs. 11–14](https://arxiv.org/pdf/1706.06537#page=4).

    T = R + G
    Q = √γ × sound / Σ
    α₁₇ = 2T / (3γ p) = 0.4 T / p

The factor √γ converts to the adiabatic sound speed. Use the actual Σ,
which differs slightly from the nominal unity. The common box height
cancels from stress ratios. Report mean Q, mean α₁₇ and the fraction
mean(G)/mean(T). Also report 0.4 mean(T)/mean(p) because time averaging
and division need not commute. The paper gives averaged quantities
without enough detail to settle that ordering. The existing
[gas reducer](../gravitoturbulence/judge.py) uses mean(T)/mean(p).
[Riols et al. 2020, §3.1, Eq. 21](https://arxiv.org/pdf/2003.01167#page=5)
use the stress-to-pressure convention, with equilibrium value 1/β
for this γ and q. The corresponding 2017 value is 0.4/β
([§3.1, Eq. 18](https://arxiv.org/pdf/1706.06537#page=5)).

Take Q, α₁₇, R and G from the [2017 Table 1](https://arxiv.org/pdf/1706.06537#page=7)
PLUTO runs with width 20 initial scale heights. PL20-64 and PL20-128
bracket the nominal five horizontal cells per initial height of C.
PL20-512 and PL20-512-β10 give the fixed-resolution cooling comparison
in [§3.4](https://arxiv.org/pdf/1706.06537#page=8). Compute their gravity
fractions from the printed mean stresses. Compare dimensionless quantities
only. Keep the local A to C cooling comparison at five cells per initial
height separate from the A to B resolution comparison at β = 10.

## Dust

Read the midplane St estimate (`stopping`), RMS gas and dust heights,
their ratio and the mean dust-weighted cell size from the [layer
reduction](../dust-layers/layers.py). St uses the mean midplane density
and mass-weighted isothermal sound speed. It is an estimate based on
separate averages. Report the maximum `dustiest` in each history window,
the largest instantaneous cell dust-to-gas mass ratio sampled every
0.1/Ω, analogous to [2020 Fig. 6](https://arxiv.org/pdf/2003.01167#page=8).
A maximum cannot recover their midplane probability distribution.

The [2020 §3.3.1, Eq. 23 and Fig. 3](https://arxiv.org/pdf/2003.01167#page=6)
dust height is the altitude at which the mean density drops to exp(−1/2)
of its midplane value. The gas width comes from a Gaussian fit. These
widths coincide with RMS heights for ideal Gaussian profiles on an
unbounded domain. Our archive has RMS heights of time-averaged mass
profiles including a cell-extent correction. The per-step history heights
use centroids only and cannot reconstruct Eq. 23.

As a separate illustration, evaluate [2020 §3.3.2, Eq. 24](https://arxiv.org/pdf/2003.01167#page=7)
at our estimated St within the paper's sampled range 0.0016 to 0.16.
Use the published β = 20 parameters unchanged in units H = Ω = 1.

    Hd/Hg = [1 + St Ω fc (s + 1) Hg² / Dz]^(−1/2)
    fc ≈ 1.3, s ≈ 2.77, Hg ≈ 0.44 H, Dz ≈ 0.013 H² Ω

Their Dz comes from the dust flux and mean concentration gradient
(Eq. 25) near the midplane at St = 0.006 and 0.016. The present histories
contain no such flux. The local fitted diffusion parameter uses a different
model. No published simulation points are inferred from the curve, and
there is no extrapolation to G. The paper and the local runs use different
cooling times, stopping-time conventions, initial conditions, gravity
sources, vertical boundaries and spatial resolutions.
