# 128³ dark matter from z = 63 to today: protocol

Registered on 24 December 2026 before the run. The owner approved it that day.

The box of the [early test](README.md) goes from z = 63 to z = 0 with the
[rank-owned TreePM](../distributed/README.md) on one node with 48 cores. The
older solver is already evolving the same box on another cluster and has reached
z = 0.62. That run is left alone. It serves as an independent comparison.

## Setup

- **Program:** `treepm-box-mpi` at revision `269d984c`, 48 ranks with one thread.
- **Initial conditions:** the 2LPT particles of the early test, SHA-256
  `47bf5ff4615bc96c91deba8f7d54ba794fc0b49187660829ed0c3f8a43969aca`.
- **Model:** 50 Mpc/h, Ωm = 0.308, ΩΛ = 0.692, 128³ particles of
  5.09 × 10⁹ solar masses/h, Plummer softening 7.8125 ckpc/h.
- **Gravity:** 256³ mesh, tree opening 0.3, short-range cutoff at 6 split widths.
  The older run uses 8.
- **Steps:** at most 0.005 in ln a, η = 0.005, up to 8 levels of halving.
- **Output:** the 60 epochs of [epochs.txt](epochs.txt). Every snapshot is also a
  restart file, so the run may be spread over several jobs.

## Limits

| Check | Limit |
| --- | --- |
| Every snapshot has 2,097,152 distinct particles, unchanged masses, finite values and positions inside the box | exact |
| Size of the summed momentum over the sum of the momentum sizes, every snapshot | ≤ 1e-12 |
| Growth of the power in the modes with \|n\| ≤ 2 from z = 63 to z = 7, against linear theory | ≤ 3% |
| Power spectrum against the older solver at z = 1 and at the latest epoch both have reached, up to half the Nyquist wavenumber of the particles | ≤ 1% in every bin |

The power spectra use a 256³ cloud-in-cell mesh with the window divided out and
bins one fundamental mode wide. No shot noise is subtracted.

The time per step, the halo mass function and pictures are reported without a
limit. A pass would not show agreement with GADGET-4 or convergence with
resolution, softening or box size.

## Amendment, 24 December 2026: momentum

Written while the run was at z > 50, before any snapshot had been measured. The
initial particles already have a summed momentum of 2.6e-11 of the sum of the
sizes, so the momentum limit as written fails for the input file. No solver can
repair that. The limit of 1e-12 now applies to the **change** of the summed
momentum since the start. The original quantity is still reported.
