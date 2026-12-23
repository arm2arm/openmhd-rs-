# Change of gauge with equal starting fields

Registered 23 December 2026, after part 3 of [PROTOCOL.md](PROTOCOL.md) failed
for one of four cases and before any evolution with this start. Only starting
fields at 8³ and 16³ had been computed. The failure of part 3 stands. This
check does not replace it.

## Why another check

Part 3 adds ∇χ and projects. The projection leaves part of the discrete curl
of ∇χ, so the two runs begin with different fields, and the comparison at the
end mostly shows that starting difference after some damping. It cannot tell
how the evolving gauge acts.

## Second start

- Take the potential of the first start and add the part of ∇χ that the
  discrete curl does not see. Conjugate gradients remove the rest of ∇χ until
  the curl of what remains is at most 1e-3 of the curl of ∇χ, in the volume
  norm.
- Scale this part to the RMS of the physical wave potential, 0.1/(2π√14).
- Do not project again. Gas, cells and velocities are unchanged.

A smaller tolerance leaves almost nothing. At 8³ a tolerance of 1e-6 keeps
0.6% of ∇χ, and 1e-3 keeps 21%. On irregular cells the discrete curl has
nearly no exact gauge freedom.

## Cases

The cases of part 3: both waves, frames `rest` and `boosted`, displaced
deforming cells at 8³, 16³ and 32³, 2N macro intervals of eight steps, one full
period. The profile is `lattice`, which solves the same equations as the C02
profile to the same tolerance with fewer iterations.

    moving-wave-ladder gauge-series WAVE N jitter sampled lattice FRAME 1e-3 2N 3 2N THREADS

## Measure and limits

D is the largest difference in B between the two runs at the end of any macro
interval, as a volume-weighted L1 norm divided by 0.1. The largest value is
used so that the result does not depend on the phase of the wave.

- The starting difference is at most one tenth of D. Otherwise the case says
  nothing about the evolution and counts as not passed.
- Observed order of D from 16³ to 32³ at least 1.8, for each wave and frame.
- D at 32³ at most 2%.
- At the end of the period the potentials still differ by at least 0.1 of the
  RMS wave potential, in the L1 norm of part 3.
- Volume, solve, positivity and mean field limits of the ladder hold in every
  step.

The order from 8³ to 16³ is reported without a limit. Whether this check can
close the open M2 item is a decision of the project owner.
