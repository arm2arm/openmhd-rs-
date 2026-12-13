# Gravity on a uniformly translating mesh

13 December 2026 UTC · [Test plan](PLAN.md) · [Work identity](CONTINUITY.md) ·
[Execution index](../../../../../tests/reference/m4_pm_grid/2dee1ae974/index.json) ·
[Builds and replays](../../../../../tests/reference/m4_pm_grid/2dee1ae974/checks.json)

**The prescribed bulk boosts passed. Gravity work remains open.**
The optional `grid` experiment moves the particle-mesh (PM) grid with
the specified uniform reference velocity. On a stationary grid the same
boost changed dark-matter acceleration by up to 9.08e−5. Translating
the grid during evolution removed that difference to roundoff.
The energy drift at rest remains measurable even without cell edits.

## What moved

The periodic unit cube contains **64 initial gas cells and 64 live
particles**. These counts are totals. The largest PM grid has 16³ nodes.
The gas uses ideal MHD with γ = 5/3, Lloyd regularization and two gas
clocks. G = 1, the scale factor is one and arithmetic is binary64.
Four shared gravity intervals of length 2⁻²⁰ include two synchronized
splits and two removals. Each path records nine states including the
initial state and both sides of each edit.

At time t the origin is s = ut. For each kick and edit the solver
uses x − s for both the integrated gas cloud-in-cell (CIC) weights
and the point particle weights. Deposit, force gather, potential
energy and the particle self term use this same grid. The
[correction](../transport/README.md) follows centroid displacement
relative to the grid since the last fit. Kick work uses laboratory
momenta. The restart seals the velocity, fit time and origin, current
time and origin, factors, centroid anchors and joint state. This
example only resumes at the registered common step.

## Acceleration and physical state

These are maximum absolute component differences from the corresponding
rest path after subtracting the boost, in code units. The comparison
covers every recorded state on both builds. Here u = (1, −1/2, 1/4).

| Grid and velocity | Gas acceleration | Particle acceleration |
| --- | ---: | ---: |
| Stationary 8³, matter at ±u | 7.120e−5 | 9.082e−5 |
| Translating 4³, 8³ and 16³, all at ±u | 0 | 0 |
| Translating 8³, all at 16u | 8.882e−16 | 1.333e−15 |

The two unit boosts gave identical stored positions, factors and
potential energies after alignment. The largest pressure difference
was 1.12e−15, rising to 1.51e−13 at 16u. Mixed and equal clocks
agreed in the recorded integrated quantities to 4.45e−16 at 8³.
Differences across builds were at most 1.14e−15. Each of the three
stationary controls reproduced the earlier physical trace values.

At 8³, independent integration of the uncorrected volume force on the
rest trajectory gave gas RMS differences of 0.04362, 0.004364 and
0.0005155 at 4, 32 and 256 samples per tetrahedron. Particle differences
were 0.005930, 0.001083 and 0.0001389. This refines integration at a
fixed grid spacing. It does not measure the error of gravity relative
to a continuum solution.

The minimum pressure exceeded 0.9978. The volume-weighted RMS magnetic
divergence maxima were 0.003828 for the linear cell least-squares fit,
0.005515 for face means and 0.005711 for limited face values, in field
per length. The geometric conservation and projection residuals stayed
below 2.16e−15 and 9.76e−12. The largest assignment used 16,846 entries
out of a bound of 20,250.

## Where the energy error remains

Use gas total energy plus particle kinetic energy plus deposited PM
energy, subtracting only the particle diagonal. Retain the gas self
binding. The [partition](budget.py) contracts changes in deposited
mass with the mean nodal potential at matching grid indices. Species
residuals below include mechanical kick work. Report the rest frame
because the work of each species changes by u · Δp under a boost.
Values are signed changes in code units on nnewl2, rounded separately.

| Rest path | Gas residual | Particle residual | Edits | Total ΔE |
| --- | ---: | ---: | ---: | ---: |
| 4³ | −3.940e−8 | +1.274e−11 | +2.867e−13 | −3.938e−8 |
| 8³ | −5.790e−8 | +1.018e−10 | +9.126e−14 | −5.780e−8 |
| 8³ without edits | −5.913e−8 | +1.018e−10 | 0 | −5.903e−8 |
| 16³ | −5.742e−8 | +9.816e−12 | +9.970e−14 | −5.741e−8 |
| 27 cells, 8³, centroid | +1.315e−3 | +4.854e−4 | 0 | +1.801e−3 |
| 27 cells, 8³, volume | +3.907e−5 | +4.276e−4 | 0 | +4.667e−4 |

The last two rows use [a different trajectory](../CONTACT.md) with
two steps of 1/256, 20 face births and 20 retirements. No cells are
added or removed. Volume assignment reduces the gas residual there.
The **particle** contribution then dominates. Keep its self term and
work in the comparison. The table uses one energy convention for both
contact paths. Earlier percentages used another convention.

At 8³ with edits, gas kick work was −3.78669e−7. Changes in cell mass
contributed +1.04573e−8 to the potential, changes in bare volume
weights +3.10517e−7 and the correction −2.06926e−10. The full
partition including edits reconstructed ΔE to within 5.45e−14 across
the active paths. Translating the grid made the two signed boosts
agree with the unboosted ΔE to 1.0e−15 at 8³. The stationary controls
gave +4.632e−8 and −1.620e−7.

The independent [continuity replay](continuity.py) compared deposited
mass changes to the spectral divergence of the deposited kick momenta.
The per-species identity held to 2.07e−17. On the adaptive 8³ rest path
the gas contribution from this difference was −5.79012e−8. Modes with
any Nyquist component contributed +1.41e−12 and the endpoint covariance
was −3.86e−19. Neither term explains the residual. The identity
includes errors in mass transport, spatial sampling and temporal
integration. It cannot distinguish them by itself.

Next compare actual face mass transfers and changing volume weights
against the momentum used by the gravity kicks. Check particle work
against position-dependent self energy on the contact control.
Require momentum, local pressure and entropy tests before adopting a
change. The solver leaves thermal energy and production defaults
unchanged. General flow, independent gravity clocks, expansion and
short-range tree forces remain outside this test.

## Reproduction

At `2dee1ae974` each system ran 18 cases including three midpoint
restarts. All six restart traces matched their uninterrupted runs
byte for byte within the same build. The archive stores 30 records
and indexes the six repeats by digest. Each case used one process,
four Rayon workers, one thread per BLAS library and 6 GiB. Maximum
reported child RSS was 41,520 KiB. Both nnewl2 and REANA checked the
joint archive and the separate contact controls. The following replay
uses Python 3.10 or later with NumPy and four workers.

```sh
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
p=benchmarks/m4/adaptation/volume/grid
python3 -B "$p/check_grid.py" --workers 4 > active.json
python3 -B "$p/continuity.py" --workers 4 > continuity.json
cargo test --locked --release -p cosmology --lib
cargo test --locked --release -p cosmology --example adaptive-gravity
cargo build --locked --release -p cosmology --example adaptive-gravity
RAYON_NUM_THREADS=4 target/release/examples/adaptive-gravity plus 8 grid 4 > plus.txt
```
