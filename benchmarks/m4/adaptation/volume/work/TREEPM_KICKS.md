# Coupling the volume TreePM force to individual gravity clocks

Registered 21 December 2026 UTC on `87a0b8f3a2`, after the
[fixed-time remap](TREEPM_REMAP.md). Use binary64 and the same fixed
physical units, gas, three particles, periodic cube of length 2, G = 1.3,
Gaussian 32³ volume CIC long solve and spline softening 0.01. Use the
base volume quadrature and fully opened point octree. Retain the
1,000,000-node and 500,000,000-short-work limits per boundary.

The long pair follows the faster of its two dyadic bins. Multiply the
active force by its stride in units of the finest step. Interactions on
the slowest occupied bin sample the synchronized ends of their stride.
Use the matched gas–gas, gas–particle and point–point short forces
on the finest clock at every boundary. Both members receive the same
time weight. A shared interior sample supplies two half-kicks. Report
the physical binding separately at the two synchronized block ends.
Never substitute a clock-weighted field for a mass derivative.

1. Check the no-split rejection, budget, identity/order and tick guards.
   An invalid request cannot advance the clock. Equal clocks must
   reproduce the instantaneous reference. For frozen positions and
   masses the trapezoidal sum of the mixed accelerations must reproduce
   the integrated instantaneous field. Require all components within
   2e−11 and net force below 2e−11 per sample. Keep the original
   fixed-time controls under regression.
2. Run an actual block with two finest gravity intervals, followed by
   an adaptive split, another block with the extra cell, then a merge.
   Give gas and particles alternating gravity bins 0 and 1 by ID.
   Start the same gas at rest with the original harmonic field. Set
   the prescribed generator velocity to (1/8, −1/16, 1/32) everywhere.
   The mesh translates through the periodic cube. Set the block width
   to 1/1024, the hydro cap to half the width and every other original
   cell cap to half that cap. Require an actual mixed hydro ledger,
   nonzero gas and particle work and movement of the generators and
   particles. Preserve the split and merge thresholds 0.95 and 0.7.
   Record the instantaneous binding jump at each edit separately from
   work during the two blocks. Gas may change density and mix on edits.
3. Before publishing, verify rejection at the final gravity call leaves
   both gas checkpoint and particles unchanged. Reopen the split
   checkpoint and reproduce the second block and merge exactly.
   Compare all cell and particle inventories, final checkpoint bytes,
   clock counts, force and energy records. Require positive pressure,
   geometric conservation within 1e−12, combined momentum, mass and
   mechanical work closure within 1e−10 in code units, mean B within
   1e−9. Report all three raw maximum independent divergences, total
   energy change with binding and the difference between work and
   negative binding change without any balancing injection. The
   spectral force need not differentiate the discrete binding energy.
   Keep the earlier independent divergence and work failures open.
4. Check the unedited first block against all-fine gravity on the same
   hydro caps. Record state errors, force evaluations and work. A
   single interval cannot establish convergence. Stop each dependent
   stage on failure. Use independent Slurm jobs with no requeue and
   at most five workers each. No collapse, adaptive cosmological
   evolution or production performance is inferred from this check.

## Initial result and failure

The [eight-cell trial](treepm_kicks_2.json) at `77098ab6b8` passes the
frozen impulse and rollback checks. The moving first block has 32
mixed-clock face commits. Compared with all-fine gravity, the largest
absolute differences are 6.68e−10 in gas integrals, 5.87e−10 in particle
position and 1.07e−7 in canonical momentum. The mixed first block has a
3.36e−5 energy change including binding even though the mechanical
work residuals are below 1.2e−15. Neither result establishes convergence.

The trajectory **fails** at the first split. A diagnostic rebuild
logged the fields around `trial_site_change` and the rejected primitive
without changing any state operations. Before the split, max |Aᵢ| is
1.54e8 while max |Bᵢ| is 0.25. On the proposed nine-cell geometry
max |Bᵢ| becomes 1.54e7 and the first recovered pressure is −9.75e12.
The solver correctly rejects that trial. At two sites per periodic axis,
opposite samples on the regular grid have the same owner. Large vector
potential components can be invisible to the initial curl and visible
after a topology change. The cause of amplification in the discrete
projection requires a separate operator test. No pressure floor, energy
repair or divergence correction was applied.

## Independent odd lattice control

Before inspecting its results, register the same rollback, matched
first block and split/restart/merge experiment on 3³ generators. This
is the smallest regular cubic lattice with distinct plus and minus
face neighbours. Use exactly the same cube, total gas mass, magnetic
field, hydro and gravity clocks, particles and every error limit above.
Use the same 0.95 and 0.7 multiples of initial cell mass, now 8/27.
The edit inventory is 27 → 28 → 27. Report the maximum absolute A and B
components at block ends and edits. Require that a rejected edit
preserves the checkpoint. Stop on failure. A pass cannot supersede the
failed 2³ test.
