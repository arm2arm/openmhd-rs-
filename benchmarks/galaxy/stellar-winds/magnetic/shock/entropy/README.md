# Excess entropy at the centre of a colliding flow

**The excess persists when the field is removed.** By the time the
shock has travelled two nominal cell spacings, the nearest cells in
the gas-only control have 12.68% more K than the downstream solution
on the original mesh and 13.98% more with quieter starting cells.
With the field, those excesses are 15.67% and 13.22%. Here K = p/ρ^γ.

The gas update accounts for most of the excess in the nearest cells.
The effect of reducing the initial offsets changes sign when the
field is removed. In the magnetic collision, the main reduction
comes from less magnetic heating. Keep ordinary heat sharing and
both meshes. The next place to investigate is how the gas update
converts the kinetic energy of opposing streams into thermal energy
at the centre.

![Pressure compared with an upper bound from exact planar states](averages.png)

## What can a cell average explain?

The [first crossing study](../crossing/README.md) found that measured
K already exceeded the downstream value before the analytic front
reached the nearest centroids. A cell can straddle the front.
Averaging its conserved state then recovering pressure counts some
unresolved kinetic energy as thermal energy.

A [follow-up calculation](AVERAGES.md) gives that explanation every
advantage. For each measured density, compute the only possible
downstream volume fraction in a mixture of the exact planar states.
Allow both incoming streams to cancel their momenta completely and
even allow the exact magnetic variance to turn into heat. This sets
an upper pressure bound at that density. All sampled nearest-cell
densities lie between the incident and downstream densities.

Before crossing, just **one of 1,536** samples exceeds this upper
bound. This weak constraint leaves the origin of the earliest signal
uncertain. Immediately after crossing 137 samples exceed it. At two
spacings **every one of the 1,536** exceeds it, including the 768
gas-only samples. Averaging the three exact states cannot explain
that result. Each row below includes 128 original labels from each
of three tiles, with pressures relative to the upper bound.

| Model and offsets | Above before / after / two spacings | Mean pressure over bound at two spacings | Cell range |
|---|---:|---:|---:|
| Magnetic, original | 0 / 29 / 384 | 9.31% | 5.69–13.40% |
| Magnetic, quiet | 0 / 82 / 384 | 5.73% | 4.53–7.01% |
| Gas, original | 1 / 26 / 384 | 8.44% | 5.30–10.90% |
| Gas, quiet | 0 / 0 / 384 | 9.45% | 8.70–9.95% |

These compare pressure to a bound **at the measured density**.
For example at two spacings the original gas-only cells have mean
p = 2.445 versus 2.469 downstream, but mean ρ = 1.992 versus
2.151. The low density matters even with nearly correct pressure.

## Tracking entropy through moving faces

For a fixed gas mass the change in L = ln(K/0.6) is proportional
to the change in specific entropy. A moving Voronoi cell exchanges
mass with its neighbours. We replayed each accepted gas substep on
a disposable copy seeded with mass times L, offset for positivity.
The native passive tracer follows both moving-face evaluations and
the volume correction. A second tracer uses the same mass fluxes
with the donor's old cell mean. Every replay reproduced the gas
state, sites and mesh after removing those tracers.

The advective contribution A is the change in tracer concentration.
The gas residual G is the final gas L less the transported L. It
includes shock dissipation, mixing and numerical error. Its precise
value depends on tracer reconstruction. H is the signed increment
from magnetic heat. Kicks and changes between steps account for less
than 1.43 × 10⁻¹⁴ on the tracked labels. We accumulate each term
along the same gas IDs, which represent changing control volumes.

![Log entropy before and after crossing and at two spacings](crossing.png)

The table gives equal-label means over the nearest pair of columns
on each tile, then equal weights for the three tiles. Entries are in
**natural-log units**. A + G + H gives the observed L to rounding,
using the native tracer. The last column gives G with the donor
tracer instead. Each case uses its own exact downstream L*.

| Model | Offset | Event | A | G | H | L | L* | Donor G |
|---|---|---|---:|---:|---:|---:|---:|---:|
| Magnetic | Original | Before | −0.00218 | 0.18337 | 0.05672 | 0.23791 | 0.12398 | 0.18383 |
| Magnetic | Quiet | Before | −0.00091 | 0.19787 | 0.04827 | 0.24523 | 0.12398 | 0.19806 |
| Gas | Original | Before | −0.00352 | 0.24727 | 0 | 0.24375 | 0.13759 | 0.24768 |
| Gas | Quiet | Before | −0.00073 | 0.25972 | 0 | 0.25899 | 0.13759 | 0.26004 |
| Magnetic | Original | Two spacings | −0.00022 | 0.19345 | 0.07621 | 0.26944 | 0.12398 | 0.19895 |
| Magnetic | Quiet | Two spacings | +0.00516 | 0.20860 | 0.03439 | 0.24814 | 0.12398 | 0.21614 |
| Gas | Original | Two spacings | −0.00673 | 0.26365 | 0 | 0.25692 | 0.13759 | 0.26866 |
| Gas | Quiet | Two spacings | +0.00129 | 0.26714 | 0 | 0.26843 | 0.13759 | 0.27445 |

All twelve combinations of field, offsets and event meet both
[registered flags](PROTOCOL.md#decisions-and-prerequisites).
Every nearest-pair tile mean exceeded L* by at least 0.10426,
and G alone by at least 0.05761 for either reconstruction,
against a required margin of 0.01. The largest change in mean G
between reconstructions was 0.00759. These are magnitude checks.
The pressure bound above tests the separate question of whether
an exact mixed cell could produce the measured value.

At two spacings the quiet magnetic mesh changed A by +0.00537,
G by +0.01514 and H by −0.04182, giving ΔL = −0.02130.
Without the field the changes were +0.00802 and +0.00349 in A and G,
giving ΔL = +0.01151. A smaller gas residual cannot explain the
improvement in the magnetic run. Removing the field also changes
force, damping, shock speed and the subsequent timestep history.
This comparison does not isolate a single magnetic operator.

## Where the entropy goes

![Advection, gas residual and magnetic heat by original column](columns.png)

The original magnetic mesh at two spacings illustrates the
difference between entropy per mass and the amount carried through
faces. The nearest cells lost 16.4% of their mass on average.
Their mean net flux of mass times L, divided by each label's
initial mass, was −0.05044. Their mean **specific** change from
advection was only −0.00022. The next column pair gained entropy
through faces, +0.02839 in the first measure and +0.03318 in the
second. The control volumes have different masses, and the gas step
also generates entropy. These two pairs alone form an open region.

Across the four configurations the next pair's specific advective
term was +0.0315 to +0.0383. Its gas residual was 0.0956 to 0.1278.
All first three pairs were behind the analytic front at the two-spacing
sample. Seven of the 1,536 fourth-pair samples were still ahead of it.

## Scope and next comparison

This is a short test of the carried-field model at N = 96 with
6,144 cells in a periodic 6 × 8h × 8h box, h = 6/N. It uses
dimensionless binary64 states, μ₀ = 1, γ = 5/3, incident density
and speed 1 and pressure 0.6. The [magnetized runs](../precision/PROTOCOL.md)
use incident Bz = 0.8, the rotating return, damping, heat sharing
and the stability watch. The other runs evolve gas alone from
identical gas input bytes. Seeds 104729, 130363 and 155921 use
offsets up to ±0.20 h and ±0.02 h per coordinate.

The [replay guide](REPRODUCE.md) covers the 19 REANA receipts,
392 matching gas substeps, verification against the earlier magnetic
trajectories and physical checks. The flags concern the original
nearest 128 cells on each tile. They give no convergence order,
long-time stability result or new release qualification. The
[undamped discrepancies](../README.md#six-archive-comparisons-failed)
and [strong-field limit](../../DAMPING.md) remain.

Next, compare the earliest gas-only steps against conservative
averages of the exact planar solution on each actual moving cell.
Resolve the changes in momentum, kinetic and thermal energy from
each face and the volume correction separately. That would locate
where a density or pressure error first survives accounting for
the actual volumes on both sides of the discontinuities.
