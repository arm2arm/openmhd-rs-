# Particle trajectories at a fixed Gaussian split

Registered 30 December 2026 after `82fb392c0` for issue #66. Extend the
[instantaneous fixed-length comparison](../PROTOCOL.md) to a short late
trajectory. Keep the existing split, softening, clocks and all old limits.
The comparison measures sensitivity to the PM grid. There is no new limit
on that sensitivity and no claim about the full expansion history.

## Frozen inputs and clocks

Use the matched 64³ nonlinear [late state](../../../LATE.md) at a = 1,
SHA-256 `01031636248e545b2330f3f7577eba82bfafeb94d5177d6a84e64066587cad5c`.
Advance all particles in binary64 to a = 1.00030 with the normal shared
kick–drift–kick step. Use the same two log-scale caps as the
[softening runs](../../../softening/trajectories/PROTOCOL.md). The short
window limits cost at 512³ with the much larger fixed cutoff. Clip only
the last interval. Cross both clocks with each of 128³, 256³ and 512³
using a single Linux release build and the same particles in the same order.

| Label | Maximum Δ ln a | Intervals |
| --- | ---: | ---: |
| s4 | 0.000078125 | 4 |
| s8 | 0.0000390625 | 8 |

Keep the periodic 100 comoving Mpc/h cube, flat ΛCDM with Ωm = 0.308,
H₀ = 100 and G = 43.0187083681447. Mass is in 10¹⁰ M☉/h and velocity
in km/s. Use q = a v. Keep direct short buckets, TSC at the unshifted
origin, comoving spline softening 0.01 Mpc/h, Gaussian length 1.171875
comoving Mpc/h and cutoff 9.375 comoving Mpc/h. Thus the split spans
1.5, 3 and 6 cells. No octree, individual clocks, gas or magnetic field.

## Prerequisites and measurements

Require the static fixed-length force checks and the late softening and
opening time controls to have passed, retaining the original coarser clock
failure and full-history halo-count miss. Before numerical work require
formatting, strict Clippy and separate REANA Rust controls. Check the
legacy 1.5-cell trajectory against the existing stepper, the nondefault
filter on moving particles against independently staged static calls,
invalid epochs and smoothing, and the previous fixed-filter CLI and
force controls. Each control requests four CPUs, four Rayon workers and
6 GiB. After these pass submit the six jobs concurrently to separate
REANA workflows. Request eight CPUs, eight Rayon workers and 20 GiB per
case, one numerical library thread and a solver timeout of 900 s.

Verify the input hash, full ordered IDs, unchanged masses, finite periodic
positions, q and v, exact scale factor and step count. Require normalized
canonical momentum drift below 10⁻¹⁰. On each mesh compare s4 to s8 with
the old time limits of 0.00207873 ε for minimum-image position RMS and
0.0005504 for relative peculiar velocity RMS. Require the four existing
[direct Fourier time gates](../../../STRUCTURE.md). Preserve any failure.

At each clock subtract the next finer mesh state from the coarser one
by ID. Measure vector RMS, maxima, changed counts and the ratio of
successive differences. Record whether each RMS decreases. Take the RMS
of the vector difference between the two clock responses and divide
by the fine-clock response RMS, separately for displacement and velocity.
Use null for zero denominators. Report signed power changes, coherence,
periodic friends-of-friends counts, enters, exits, same-group pairs added
and lost on each time and grid comparison. Keep the original groups of
64 or more particles and linking length of 0.2 initial mean spacings.
This window beyond a = 1 has no matched GADGET endpoint.
