# Why shorter gravity steps leave the energy error in place

13 December 2026 UTC · [Published baseline](https://github.com/arm2arm/openmhd-rs-/blob/aa770df081b6f13c95518d5e1e6782bbc6d2c3c8/benchmarks/m4/topology-clocks/GRAVITY.md) · [Plan](PLAN.md) · [Measured values](measurements.json)

On an 8³ force grid with a fixed gas schedule, reducing the gravity interval by a factor of eight changed the pair energy budget residual from **+0.0758260%** to **+0.0758054%**. That is a 0.027% reduction in the absolute residual. The remaining error mainly involves gas work and the difference between the particle force and the derivative of the discrete pair potential along the sampled path.

## What ran

An additional measurement driver used the unchanged solver libraries at [6f7901a721](https://github.com/arm2arm/openmhd-rs-/commit/6f7901a7210314fdeaa08da9495addb493b7a439). The 27 moving gas cells and 64 live particles in a periodic unit cube advanced for 2H, with H = 1/256. Expansion was disabled. The two gas ceilings were h and h/2. For each fixed h, gas advanced and particles drifted every h. The opening and closing half kicks for each gravity interval used a common force clock. The mesh generators followed the original prescribed trajectories. There were no owner edits inside the force windows.

All 12 new REANA cases completed the prescribed contact, restart, applied-work and independent spectral checks. No bound was set for accepting the total energy drift. Both species gravitated in every case. The residual below is the final minus initial sum of gas total energy, particle kinetic energy and the inter-carrier part of the deposited PM energy, in code units. The percentage uses that same initial sum. Changing the grid also changes that denominator.

## Gravity interval at fixed 8³ force grid

| Gas interval | Gravity interval | Force intervals | Total residual | Relative drift | Particle kinetic gain minus spectral work |
| --- | --- | ---: | ---: | ---: | ---: |
| H/4 | H | 2 | +1.79616011e-03 | +0.0758260% | +4.2135e-07 |
| H/4 | H/2 | 4 | +1.79583644e-03 | +0.0758123% | +1.0541e-07 |
| H/4 | H/4 | 8 | +1.79571014e-03 | +0.0758070% | +2.6356e-08 |
| H/8 | H | 2 | +1.79615996e-03 | +0.0758260% | +4.2134e-07 |
| H/8 | H/2 | 4 | +1.79583633e-03 | +0.0758123% | +1.0540e-07 |
| H/8 | H/4 | 8 | +1.79570995e-03 | +0.0758070% | +2.6346e-08 |
| H/8 | H/8 | 16 | +1.79567281e-03 | +0.0758054% | +6.5930e-09 |

## Force grid at fixed h and gravity interval H/8

| Grid | Total residual | Relative drift | Deposited total residual, including self terms | Lowest pressure |
| --- | ---: | ---: | ---: | ---: |
| 4³ | +2.42485148e-04 | +0.0125003% | +1.93550689e-04 | 0.981491 |
| 6³ | +2.76800293e-04 | +0.0132322% | +4.38185315e-04 | 0.981491 |
| 8³ | +1.79567281e-03 | +0.0758054% | +9.87965824e-04 | 0.981491 |
| 12³ | +1.90442727e-03 | +0.0736010% | +1.34764434e-03 | 0.981491 |
| 16³ | +1.32649425e-03 | +0.0495432% | +9.85408707e-04 | 0.981303 |
| 32³ | +1.62459308e-03 | +0.0585874% | +9.80020236e-03 | 0.981422 |

A finer mesh changes the force. At this fixed, small carrier count the drift varies nonmonotonically. No grid can be selected as more accurate from the drift alone.

## Accounting for the 8³ case at H/8

An independent NumPy reconstruction assigned each carrier to eight grid vertices. It checked the acceleration, potential, mass, momentum, mechanical work, particle drift and impulse at the recorded endpoints. For each pair of adjacent samples, positions and gas masses were interpolated on straight segments, split at every grid plane. Five-point Gaussian quadrature integrated the mass and position derivatives of the assignment energy on each piece. Equality of the result to the potential difference gives an accounting check. The division into gas and particle terms depends on these paths.

| Contribution | Code units |
| --- | ---: |
| Gas energy gain plus potential change from transferred mass, less spectral work along the centroid paths | +1.31114957e-03 |
| Gas spectral work less work from the pair-energy gradient | -5.46000270e-07 |
| Particle kinetic gain less spectral work along the particle paths | +6.59295693e-09 |
| Particle spectral work less work from the pair-energy gradient | +4.85062652e-04 |
| **Sum** | **+1.79567281e-03** |

The first contribution accounts for 73.0% of the residual under this convention. The particle kinetic gain follows the spectral work increasingly closely as the gravity interval shrinks. The particle spectral work still differs from the pair-energy derivative. Simply replacing the spectral acceleration by the gradient would compromise momentum balance. With the recorded cloud-in-cell convention, the largest component of the net mass-weighted gradient was 0.734, compared with 1.53e-15 for the current spectral gather. Derivatives on grid planes are one-sided.

The next useful experiment is to vary the number and placement of gas gravity sources per cell at fixed force grid and time resolution. Check transfer work, pressure and momentum together. Keep the unmodified solver as the control.

## Evidence and failed preflights

The largest absolute numerical replay discrepancy or normalized face replay residual among the 13 diagnostic traces was 9.391e-14, below the 1e−10 check. The source of the total energy drift is still under investigation. These are short single-process controls with 8 Rayon threads and one BLAS thread. They use synchronized gravity and two local gas bins. Distributed adaptive cosmology remains open.

The initial comparison required identical checkpoint digests from different executables. All 107 physical lines matched on Newton, but the checkpoint also records a hash of the executable. Moving the same binaries from Newton to REANA changed some final gas values by up to 1.74e−18 in the original run. A subsequent Newton review stopped before the simulation because the compute node lacked NumPy. Both REANA drivers were then rerun on REANA. Each exactly reproduced its own physical output and restart digest, and the 107 common physical lines agreed with the independent REANA archive. The 32³ workflow creation request failed in transport. Two registry checks found no created workflow. The replacement used identical staged input hashes.

[Second control](REPLAY.md) · [Same-platform protocol](SAME_PLATFORM.md) · [REANA repeat](REANA_HOST.md) · [Replay code](review.py) · [Driver](contacts.rs) · [Compressed traces](traces.json.gz)

## Recheck the traces

The following commands require Python 3 and NumPy. In the directory containing this report, run

```sh
python3 -B replay.py
```

## Same-platform verification

Newton job 1755 ran both unmodified binaries again with eight threads each. A direct byte comparison on the compute node and a separate comparison of the collected logs reproduced all 108 baseline rows and all 381 diagnostic rows including the final restart digest. NumPy was not needed for this comparison. REANA separately replayed the compressed archive with NumPy and verified all 13 diagnostic traces. [Binary hashes, replay checksums and workflow outputs](receipts.json)

## Reproduce the instrumented run

Use an isolated checkout of the linked solver revision. Put the supplied `contacts.rs` at `crates/cosmology/examples/adaptive_gravity/contacts.rs` in that copy. The example uses the unmodified solver library. For the H/8 gas interval, H gravity interval and 8³ force mesh, run

```sh
cargo build --release --locked -p cosmology --example adaptive-gravity
SUBDIV=8 GROUP=8 SIDE=8 RAYON_NUM_THREADS=8 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 target/release/examples/adaptive-gravity contact mixed 8 > gas8-kick8-pm8.log 2>&1
python3 -B review.py gas8-kick8-pm8.log
```

The trace filename encodes `SUBDIV`, `GROUP` and `SIDE` in that order. SUBDIV is the number of gas intervals per H, GROUP is the number of gas intervals between force updates and SIDE is the number of force mesh nodes per axis. The replay uses the original logged data. The hash of a fresh checkpoint depends on the executable and floating-point environment.
