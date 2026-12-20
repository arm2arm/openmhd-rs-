# Resolved gas and dark matter forces with the same PM modes

20 December 2026 UTC · [M4 and issue #15](https://github.com/arm2arm/openmhd-rs-/issues/15)

## Protocol

The [independent force comparison](PLAN.md) separated the error due to
remapping from the error shared by both gas assignments. Test whether
the smoothing from depositing and gathering onto the grid explains
the latter. Preserve the existing force law, restart identity and
acceptance decisions. This is an opt-in numerical experiment.

Keep the adaptive quarter-box test, binary64 code units, periodic unit
cube, G = 1, no expansion, γ = 5/3, capped Lloyd motion, two gas
levels and three gravity levels. Replay all 19 previously measured
closing states with one and four workers. The first 8³ close is
duplicated across two trajectories. Use each original gas law
(volume CIC and transported fit) with ordinary CIC on the particles.

For each state solve the periodic Poisson equation over all integer
triples with 0 < max |kᵢ| ≤ K. Take K = 1 on all three grids and
also K = 3 on 8³ and K = 7 on 16³. Exclude every Nyquist plane.
Use both the ordinary kernel restricted to this band and the same
kernel multiplied by ∏ᵢ sinc(kᵢ/N)⁻⁴, where sinc(x) = sin(πx)/(πx)
with sinc(0) = 1. One CIC hat contributes two powers at deposit and
two more at gather. The correction describes the unaliased window.
Finite sampling, subcell phase and transported nonuniform weights can
violate that model, especially near Nyquist.

Apply the same real even multiplier to accelerations, potential,
particle diagonal subtraction and reciprocal face interactions.
Keep the gas self energy. Compare forces with the independent
continuum band sum over Voronoi volumes and point particles. Check
the compensated and raw Rust fields, potentials, deposited energy
and particle diagonal using a direct mode sum on the actual rows.
Require agreement and net force within 1e−10 in code units. Require
all native trajectory records and numerical checkpoint states to
match the earlier measurements, and require identical output on both
worker counts. Reject switching kernels during held kicks.

Report unweighted RMS acceleration error separately for gas and dark
matter and count increases as well as decreases. Count all 16 blocks
on 8³ once. Only compare errors within a fixed band. The numerical
hypothesis is that the correction reduces both species' combined-source
errors on the common band. Report each failure and check the interior
bands separately. These measurements cannot establish accuracy for
omitted modes, real-space short forces or the subsequent trajectory.
Do not use the correction for a collapse run on this evidence.
