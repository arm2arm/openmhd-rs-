# Tests of the dust

Written on 25 December 2026. The dust is a fluid without pressure in the cells of the
gas. It moves relative to the mesh and exchanges momentum with the gas by drag.

These are development tests, and they run with `cargo test --release -p galaxy-sim
--test dust`. The exact solutions were fixed first. The limits were set **after** the
first runs on a laptop, so they guard against later mistakes and are not predictions.

| Test | Compared with | Limit |
| --- | --- | --- |
| Uniform drift, stopping times 1, 0.03 and 1e-4, ratio of dust to gas 0.5 | Exponential decay, total energy and momentum | 1e-8 |
| Sound wave with as much dust as gas, stopping times 3, 0.1, 0.01 and 1e-4 | Linear equations, integrated with a fourth-order method | n = 16: 7%, density of the dust 15%. n = 32: 2% and 7% |
| Gas and dust displaced on their orbit, stopping time 0.5 | Epicycle with drag | 6% (n = 8), 3% (n = 16) of the first velocity, for the worst cell |
| Settling in a gas layer, stopping times 0.1, 1 and 5, to t = 1 / Ω | Oscillator with drag | 0.005 (n = 8), 0.0015 (n = 16) of the first height |
| Settling against diffusion, to t = 20 / Ω | Height 1 / √(1 + t_s Ω² / D) ([Dubrulle et al. 1995](https://doi.org/10.1006/icar.1995.1058)) | 2% (32 levels), 1% (64 levels) |
| Gas and dust at rest with their own gravity | One-dimensional equations of the balance | 2%, mass-weighted rms of the density |
| 2 and 5 processes | One process | Same bits |

n is the number of cells per unit length. The stopping time 1e-4 is far shorter than the
time step.
