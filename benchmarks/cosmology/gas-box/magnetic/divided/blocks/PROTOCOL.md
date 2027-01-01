# Distributed magnetic gas with individual dark matter clocks

31 December 2026. Extend the [shared-clock tests](../PROTOCOL.md) after
the measured parity of both carried-field drivers. The reference is
the undivided [magnetic block driver](../../clocks/README.md) at the
local integration of #551 and the shared-clock follow-up to #561.
Keep the existing shared mode and its rejection of clock flags. The
new mode opts in before the first step, pins its clock in the companion
checkpoint and refuses a change at restart.

The gas, heat, force, potential and PM field retain their outer schedule.
Only dark short-range pairs use finer dyadic intervals in ln(a). Apply
the opening and closing kicks once. Reject insufficient depth or a failed
gas solve without mutating the live state on any rank. Keep the existing
double precision, periodic boundaries, comoving variables and ideal gas
with γ = 5/3. No refinement, stars, sinks or winds. These checks cover
the separate carried-field application. They leave the full moving MHD
solver, the failed field-growth comparisons and the shock study open.

## Rust controls before MPI measurements

On the original nonuniform field fixture, bring two particles on adjacent
z planes to 0.2 initial spacings across the midplane. Test 1, 2 and
uneven 3 owners at 16³, also an 8³ cut with empty owners. Use η = 1e-7
and maximum bin 8. Require more than one occupied bin, nonzero fine
kicks, the same bin and pair counts as the undivided solver, and the same
two gas endpoints before and after the intermediate Hilbert sort to the
original 1e-11 relative tolerance with denominator max(1, |reference|).
Require positive gas mass and heat, a permutation of labels and migration
on both large multi-rank cuts. Compare a bin-zero trial with the shared
update exactly. Reject inconsistent controls, unsupported particle clocks,
a changed clock, depth exhaustion, adaptation and a post-drift magnetic
failure. Include the existing magnetic and dark block regression tests.

## Independent MPICH controls

Use the [previous 128³ catalogue generator](../run.py) with
x replaced by x − 0.25 sin(2πx/50) in comoving Mpc/h. Keep its three
velocity components and group 8³ input particles per gas cell. This
perturbation gives nonzero starting dark accelerations. Run from 1/64
to 0.0162 in scale factor. Use the same 50 Mpc/h volume, counted gravity,
one thread per rank and 16³ elements of each species. Run the following
cases independently on REANA after the Rust controls.

* For η = 0.0001 and maximum bin 8 use both zero and 1e-14 h G seeds.
  Compare the undivided reference with 1, 2 and uneven 3 MPI ranks.
  Require a genuine split in the occupied bins and fine pair kicks
  during the interval. Require identical clock reports across layouts.
* With the nonzero seed, stop after one synchronized step and change
  2 → 3 and 3 → 2 ranks. Require byte-identical physical records and
  restart files against uninterrupted execution on the receiving layout.
  Compare a bin-zero run at η = 1 with the unchanged shared driver.
* Reject a changed η, a changed maximum bin and a change to the shared
  clock. Also change the motion label to match the wrong clock to test
  the binary binding independently. Reject damage to the companion.
  On each rejection the directory must be unchanged.

Compare the complete native gas and dark state, exported field, potential,
heat, magnetic and total energy accounting, and history without wall time
to the same 1e-11 bound. Report exact agreement separately. Check finite
states, positive masses, volumes and internal energies and full label
coverage. Both normalized divergence diagnostics use Σ V h |D| / Σ V |B|,
where h = V^(1/3). D is the fitted gradient trace or the sum of outward
arithmetic face fluxes divided by volume. Both are undefined at zero
field. Record memory and communication by process. Do not infer magnetic
subcycling or cluster speedup from this experiment.
