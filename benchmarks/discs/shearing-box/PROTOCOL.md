# Tests of the disc box

Written on 25 December 2026. The box follows a small piece of a gas disc on its
orbit. x points away from the star, y along the orbit and z up. The angular
velocity is Ω = 1 and the shear is q = 3/2, as around a point mass.

These are development tests, and they run with `cargo test`. Small runs were made
on a laptop while the code was written, **before** the limits below were set. The
limits are therefore guards against later mistakes. They are not predictions. The
exact solutions were fixed first and did not change. A comparison with published
turbulent discs needs its own protocol, frozen before the runs.

## The orbit (`crates/galaxy-sim/tests/disc.rs`)

A flat box of n × n × 4 irregular cells that repeats in z. No gravity of the gas.

| Test | Compared with | Limit |
| --- | --- | --- |
| Undisturbed orbit for four alignments of the box | Rest | Relative density and velocity error 1e-2 (n = 8), 3e-3 (n = 16) |
| Displaced orbit | Epicycle with frequency Ω | In the test |
| Wave that the shear winds up | Linear equations, integrated with a fourth-order method | 25% (n = 16), 6% (n = 32) |
| All cells moved by a constant | The same run without it | Rounding errors |
| Uniform gas that cools with β = 10 | exp(-t Ω / β) | Rounding errors |
| 2 and 5 processes | One process | Same bits |

## Gravity of a layer (`crates/galaxy-sim/tests/layer.rs`)

The layer repeats along x and y, with sliding sides, and has empty space above and
below. The box is 6³ and the grid has n³ cells.

| Test | Compared with | Limit |
| --- | --- | --- |
| Gaussian layer, in the middle and near a wall | Exact force ([Rendon Restrepo & Gressel 2026](https://arxiv.org/abs/2510.10070), Eqs. 16 and 17) | 1% (n = 16), 0.4% (n = 32) of the largest force |
| Wave along x and y with a Gaussian profile, at three times | One-dimensional integral of the exact Green function | 10% (n = 16), 2% (n = 32) |
| 500 scattered points | A finer grid with a wider near zone | 0.2% rms |
| Sum of all forces | Zero | 1e-10 |

## A layer with its own gravity (`crates/galaxy-sim/tests/slab.rs`)

Isothermal gas between closed walls at z = ± 3, held by the star and by itself. The
surface density and the speed of sound are 1, so that G = 1 / (π Q). There are n
cells per unit length in the middle plane, and cells of about equal mass above it.

The reference `growth.py` solves the linear equations of this layer as a matrix
problem with 160 or 320 levels. This is the problem of Goldreich & Lynden-Bell
(1965). The wave starts with the same relative change of density at all heights and
without motion. That start contains other modes than the growing one, so the test
compares the whole history of the surface density and not a fitted rate.

| Test | Compared with | Limit |
| --- | --- | --- |
| Rest, Q = 1, to t = 4 | Exact profile | 4% (n = 6), 3% (n = 9), mass-weighted rms of density and velocity |
| Q = 0.5, k = 1, to t = 4 | Growth by a factor of 45.6 | 20% (n = 6), 12% (n = 9) of the largest value |
| Q = 1, k = 1, to t = 6 | Growth to 1.51 and return | The same |

The start is 0.1% for the growing wave and 3% for the stable one. A first trial with
0.1% for the stable wave failed: the irregular cells make noise of about 1%, which
hid the wave.
