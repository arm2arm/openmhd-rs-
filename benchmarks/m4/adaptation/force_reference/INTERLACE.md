# Two interlaced particle lattices with live gravity kicks

20 December 2026 UTC · [M4 and issue #15](https://github.com/arm2arm/openmhd-rs-/issues/15)

## Experiment

The [particle placement sweep](SAMPLING.md) found smaller worst sampled
force errors on two grids, with exceptions at individual placements.
Check the diagonal pair in an actual time integration. At each gravity
sample keep the transported gas weights and replace each particle row
with the mean of the two compensated cloud-in-cell (CIC) rows. Shift the
second grid by d = (h/2, h/2, h/2) for mesh spacing h. Use this same
choice at every kick, energy check and diagnostic. The control uses
one compensated grid in the same Fourier band. Both choices are opt-in.

For the forward FFT store the gas mass plus half the particle mass on
the real grid and half the particle mass on the shifted imaginary grid.
If F is its transform and H(k) is the conjugate of F(−k), the two real
input transforms are A = (F + H)/2 and B = (F − H)/(2i). The physical
source is A + exp(−i k·d) B for angular wave vector k. Apply the same
compensation as [the one-grid method](BAND.md). For each inverse FFT,
multiply the field by 1 + i exp(i k·d) to obtain the original and shifted
target values as its two components. Gas gathers only the real part.
Particles gather the mean. Retain the gas self energy. Remove all four
particle self products using the real kernel at equal offsets and the
imaginary kernel at lag plus d for the two transpose cross terms.

## Checks specified before measuring

Keep the quarter-box periodic fixture (64 initial gas cells, 64 live
particles, unit cube, G = 1, binary64, γ = 5/3, fixed scale factor),
its mass thresholds, capped Lloyd motion, two gas levels and either
three gravity levels or uniform fine gravity. Use the existing limiter,
time caps, geometric checks, reciprocal impulse and mechanical work
limits. Report the independent cell least-squares, face-mean and
limited-face divergence estimates. The band omits short forces.

1. Check direct signed Fourier sums on odd and even grids, reciprocal
   face work, masked impulses and rejection of a law change during a
   held block. Check both example and workspace builds.
2. On 8³ PM grids compare one and two lattices for K = 1 and K = 3.
   Check the first block against a separate NumPy calculation with
   explicit particle rows. Require acceleration, energy, diagonal and
   mass derivatives to agree within 1e−10 in code units. Check both gas
   assignments at each sampled close. Do not mix the bands.
3. After the opening checks, test repeated edits, deterministic worker
   replay and restart with a change of rank count. Require matching
   physical output and checkpoint bytes for the same configuration.
   Reject a change of particle rule or cutoff. Report energy jumps
   separately from kinetic work and the changing binding energy.
4. Compare the cost of the same force solve at matched positions and
   mode count. Count both additional interpolation and FFT work.
   Preserve any slowdown.

The tests cover a short nonexpanding interval. Neither an exact restart
nor the force identity qualifies a collapse, a long-time energy budget
or a distributed Poisson solve.
