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

### Operator diagnosis and guard

On a regular periodic 2³ lattice the two opposite faces of a cell join
the same pair of owners. Their exact curl contributions cancel and only
rounding remains. The screen in the normal equation is built from that
rounding, scales as its square and leaves an inverse gain proportional
to 1/ε. The residual of the perturbed system stays small, so the solve
used to succeed and store the large invisible potential seen above.

The [projection](../../../../../crates/mhd-vector-pot/src/moving3/projection.rs)
now rejects a nonzero induction request on any row whose largest scaled
coefficient h|g| is at most 64ε. It changes no coefficient or target.
A uniform state and a zero request still pass. With the guard at
`854aef7f` Slurm 8001 stopped all three eight-cell controls in the first
block, **including the rollback and matched-block controls that had
passed**. Those two passes held an unphysical potential and do not
support the method. Their records remain in `treepm_kicks_2.json` and
the tests can be rerun at `77098ab6b8`. A regression now requires the
rejection with an unchanged checkpoint.

The three controls on 3³ passed with the same build. Their 18 printed
field, block, edit, comparison and restart records match the runs below
exactly. The guard does not measure accuracy on 3³ or show that the
irregular divergence tests pass.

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

## Odd lattice results

The [raw three-site control](treepm_kicks_3.json) at `1f3548e628`
passed the registered rollback, matched-block and adaptive replay
checks. Slurm 7913 stopped after all seven guard tests passed because
single-threaded libtest prepended the test name to three of the
15 lines. Jobs 7914–7916 had no scientific output. Slurm 7921
verified the binary and input digests again and stripped only the
`test path ... ` prefixes. All 15 sorted records matched the prior
run byte for byte. Jobs 7922–7924 used that same release binary.

| Quantity | First block | After split, second block |
| --- | ---: | ---: |
| Gas cells | 27 | 28 |
| Mixed-clock face commits | 216 | 232 |
| Long solves | 6 | 6 |
| Short interactions evaluated | 84,944,046 | 213,014,152 |
| Maximum absolute net force | 1.32e−15 | 4.83e−15 |
| Maximum geometric conservation residual | 0 | 2.86e−21 |
| Gas work | 2.82574e−6 | 8.48485e−6 |
| Particle work | 5.86965e−4 | 7.97988e−4 |
| Gas energy minus work, change | 5.66e−15 | −4.81e−15 |
| Particle kinetic energy minus work, change | −2.40e−17 | −1.39e−17 |
| Total energy change including binding | 3.43879e−5 | 3.91654e−5 |

The split and merge changed instantaneous binding by +1.64028e−8 and
+8.95878e−8. The largest absolute change in any conserved gas or
particle total at an edit was 2.67e−15 or less. Pressure stayed above
0.99998. After the second block, maximum independent divergence was
1.04e−7 (linear cell least squares), 2.18e−7 (arithmetic face mean)
and 3.54e−7 (limited face reconstruction). After the merge the last
measure reached 4.28e−7. The split checkpoint had 5,611 bytes. Reopening
it reproduced the second block, selected the same child for retirement
and returned all 5,443 final bytes unchanged.

The mixed and all-fine first blocks differ by at most 5.93e−8 in gas
integrals, 3.49e−10 in particle position and 4.85e−8 in specific canonical
momentum. The all-fine variant uses three long solves. This short test
establishes neither a speed advantage nor convergence. The nonzero
energy residual with binding, the independent divergence trends and
the two-site failure remain open. This test has prescribed translation,
fixed physical scale and one process.

To reproduce the three-site experiment after the original controls,
use the pinned source with the project toolchain and run the following
tests in order, stopping on failure.

```sh
set -eu
for case_name in rollback matched_first_block split_restart_merge
do
  cargo test --release --locked -p cosmology --lib \
    "mesh::volume::tests::short::coupled::evolve::odd_${case_name}" \
    -- --ignored --exact --nocapture
done
```
