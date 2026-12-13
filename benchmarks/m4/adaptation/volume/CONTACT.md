# Two PM assignments through the same changing contact

13 December 2026 UTC. This follow-up holds the original
[27-cell contact comparison](../../topology-clocks/GRAVITY.md) fixed.
Run `contact probe-centroid 8` and `contact probe-volume 8` on the same
locked release of the adaptive-gravity example. Use the same mixed
gas clocks, three contact refinements, 64 live particles, fixed scale
factor, 8³ cloud-in-cell gravity mesh and two H = 1/256 intervals.
Keep the original contact, positivity, momentum, mechanical work,
geometry, face replay, periodic mean and synchronized restart checks.
Use eight Rayon threads and one BLAS thread per independent case.
Repeat the adaptive mixed and restart comparison on this build.

Only the gas deposition and its transpose gather change. Keep the
particle kick, gas work and hydrodynamic terms fixed. Record both
potential conventions on both trajectories, including the full
deposited energy. For the centroid model also report the old pair
energy excluding every carrier diagonal. For both gas models report
the energy excluding just the particle diagonal. Check the original
centroid trajectory against the published mixed trace without
requiring an identical executable hash across builds.

At each of the three snapshots independently reconstruct both fields,
the centroid diagonal, gas volumes and tetrahedral force comparisons.
Require agreement with the applied acceleration, particle drift,
primitive pressure, mean field, work, mass and total momentum within
10⁻¹⁰ in unit box scales. Require the volume sampling RMS to fall with
refinement as in the [adaptive protocol](PLAN.md). Compare changes in
the sum of gas total energy, particle kinetic energy and potential
energy, on both trajectories with both diagnostics. Report the signed
residuals. There is no registered physical acceptance threshold for
this short test. Changing the gravity estimator can change the
residual even on an identical trajectory.

## Measured energy changes

The [matched trajectories](../../../../tests/reference/m4_volume_cic/4fe11a1392/index.json)
at `4fe11a1392` used the same initial gas, particles, mesh and PM
weights. The centroid control reproduced the published mixed run on
each platform. All 20 face births and 20 retirements occurred on both
paths. Pending work crossed 24 of these events. Pressure remained above
0.9814. At the finest contact review both runs made 30,810 exchanges
between gas timestep levels.

Each row applies a single definition of potential energy to both runs.
The columns identify which acceleration advanced the state. Percentages
are the signed final minus initial sum of gas total energy, particle
kinetic energy and the indicated potential, divided by that same
initial sum. The two columns have a common denominator within each row.
The diagonal is the contribution of a carrier interacting with its
own deposited mass.

| Potential used for measurement | Centroid kicks | Volume kicks |
| --- | ---: | ---: |
| Centroid, remove every carrier diagonal as in the original comparison | +0.075826% | +0.025807% |
| Centroid, full deposited | +0.074158% | −0.017736% |
| Volume, full deposited | +0.066433% | −0.029534% |
| Centroid, remove particle diagonals only | +0.081277% | +0.027775% |
| Volume, remove particle diagonals only | +0.076765% | +0.021350% |

With the original diagnostic the absolute drift fell by 66.0%.
With the volume diagnostic retaining gas self binding and excluding
particle diagonals it fell by 72.2%. Retaining particle self terms
changes the sign on the volume trajectory. There is a residual with
every convention. These are short, synchronized gravity intervals.
The [earlier centroid study](../../../../tests/reference/m4_contact_gravity/6f7901a721/force-clock/README.md)
also found that an eightfold reduction of the kick interval at fixed
gas schedule changed the residual by only 0.027%. The volume method
still needs its own force-grid and time comparisons.

The [independent calculation](contact.py) recovered the gas and particle
impulses, motion of the particles, both PM energies, volume forces,
pressure and kick work to within 1.56 × 10⁻¹⁵ in absolute code units.
The largest inter-platform difference in a recorded physical quantity
was 2.07 × 10⁻¹⁶. The volume trajectory's maximum volume-weighted
RMS magnetic divergence was below 2.44 × 10⁻⁵, 4.00 × 10⁻⁵
and 7.86 × 10⁻⁵ in the independent cell least-squares, face-mean
and limited-face operators respectively.

## Regression controls and replay

Each platform ran two contact comparisons and three adaptive controls.
The first Slurm wrapper rejected valid contact progress messages on
standard error. Both solvers had returned zero. The [updated wrapper](run_contact.py)
accepts only the recorded progress format. Reruns produced the same
output hashes, including restart hashes. On REANA one initial start
failed in transport. The same verified, still unstarted mixed workflow
then ran once.

Direct and restarted adaptive volume traces were identical on each
platform. They reproduced all 11,479 physical rows of the earlier
[8³ adaptive runs](README.md) on the same platform. The retained-site
control agreed with the original 13 physical rows within 2.78 × 10⁻¹⁷.
The [archive](../../../../tests/reference/m4_volume_cic/4fe11a1392/traces.json.gz)
stores the contact and retained-site logs plus the new binary's
four checkpoint lines per platform. The [verifier](verify_contact.py)
reconstructs the direct and restart streams from the earlier physical
records and verifies both digests. Workflow
`ed60f788-f319-43a4-84e1-5bb1a6d647ec` replayed all ten logs on REANA.

Run the following from the repository root with Python 3 and NumPy.
The replay uses two independent workers. Each contact experiment used
eight Rayon workers, each other control four, with 6 GiB per run.

```sh
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 -B benchmarks/m4/adaptation/volume/verify_contact.py
cargo build --locked --release -p cosmology --example adaptive-gravity
target/release/examples/adaptive-gravity contact probe-centroid 8
target/release/examples/adaptive-gravity contact probe-volume 8
```
