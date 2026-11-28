# M2c spatial refinement on a smooth periodic deformation

## Registered experiment

Use the nonlinear coupled gas and vector-potential solver and the translating force-free helix of [the finite-step reference](M2C_SMOOTH_STEP.md). The common final time is 1/32, the physical helix has amplitude 0.05, and the mean field is zero. Compare both initial and final fields to the analytic magnetic field integrated over each actual rectangular Voronoi cell. Record the volume-weighted L1 vector error divided by the analytic L1 field magnitude, relative RMS vector error, alignment, and independent divergence diagnostics. Use the 8³, 16³ and 32³ levels in resolution order. The spatial target is a log-log L1 order of at least 1.8 and finest relative L1 error at most 0.1. Retain all measured levels and failures.

First run the original 8³ example at 16 equal steps with two threads and 8 GiB in a two-hour REANA workflow. Reuse the immutable, hash-verified build of the solver now on main. Retain the entire standard output or a timed-out prefix, the standard error, the binary identity and the service outcome. The original 27- and 64-cell observations remain independently available.

At finer levels divide every original periodic generator interval into equal subintervals. Interpolate the initial position and axial speed of inserted planes linearly between the two original planes, including across the periodic seam. The finer clouds then sample the same material motion, and gaps remain positive through the common final time. The independent field reference uses face midpoints, actual interval lengths and the three analytic sinc factors. Use 16, 32 and 64 steps at 8³, 16³ and 32³ respectively and report the timestep contribution separately using paired refinements. The nonlinear coupled helix and the kinematic F01 periodic shear and one-box crossing have separate initial data, trajectories and verdicts.

A scalable geometry implementation must export the same primary cell and shared-face quantities and the complete active bisectors at each vertex. Compare the overlapping sizes to the exact all-pairs backend by persistent ID, including seam-crossing labels, support sets, shape moments and their derivatives. Retain resource usage and compare the coupled outputs, including both stage budgets, the positive pressure and the configured mean. The remaining general moving-MHD gates are listed in [the stage specification](MOVING_MHD_STAGE_SPEC.md).

## Original 512-cell result

The original executable exited after 207.93 seconds with `ResourceLimit("predicate operations")` during geometry construction. It emitted zero field samples or accepted steps. The job used two CPU threads. Its peak child RSS was 21,580 KiB. [Native result](results/m2c_spatial/original-n8-s16/result.json) · [Diagnostic](results/m2c_spatial/original-n8-s16/stderr.txt) · [REANA identity](results/m2c_spatial/original-n8-s16/terminal.json).

## Scalable implementation

For a complete periodic Cartesian product, squared Euclidean distance is a sum of three independent one-dimensional distances. Each positive Voronoi face lies halfway to the next plane on its axis. Each rectangular vertex has eight nearest periodic sites, including its owner. The builder enumerates the seven bisectors explicitly, retains both persistent IDs and wrapped-image shifts, and evaluates cell and face second moments from the rectangular intervals. For separable velocities, the three axial bisectors continue to determine that vertex along the smooth trajectory. The original clipping and multiple-vertex determinant algorithms provide the overlapping reference. Incomplete products use the general oracle.

For connected components with at least 128 ungrounded unknowns, the swept-volume correction uses the original grounded, area-weighted graph Laplacian with Jacobi-preconditioned conjugate gradients. Both the correction solve and the all-ones condition estimate check the residual against the original weighted edges. Each cell still has to satisfy the relative geometric conservation tolerance of `1e-12` after face exchanges. The small direct factorization supplies the reference. Regression cases cover the grounded-cycle inverse analytically, nonzero predictor and corrector defects, comparisons of supports and derivatives, periodic self-images, and irregular and invalid inputs.

Compare the 27- and 64-cell deforming helix at 16 steps against its published all-pairs output. Require matching row inventories and a maximum absolute difference of at most `5e-10` in the emitted quantities in code units. The iterative solver's integer iteration count is recorded separately. Apply the existing geometry, conservation, configured mean, pressure, solver residual and magnetic-energy ledger checks at every size. The reference and spatial error measurements use the independently computed cell averages. [Reduction code](../../scripts/review_m2c_spatial.py).

## Measured reference comparisons

REANA built revision `04013e0` with Rust 1.85.1 and passed workspace formatting, strict Clippy, release compilation and discovery. All eleven independently submitted regression selections passed. They include comparisons with the exact all-pairs oracle for moving face moments, periodic self-images, persistent image keys and the complete active vertex supports. [Build receipt and compiler logs](results/m2c_spatial/04013e0b2e/build.tar.gz) · [Native outputs and independent reductions](results/m2c_spatial/04013e0b2e/overlap-and-controls.tar.gz).

| Cells | Original run, seconds | Product run, seconds | Largest absolute difference across compared output columns | Final relative L1 field error |
| ---: | ---: | ---: | ---: | ---: |
| 27 | 17.70 | 0.238 | 6.21 × 10⁻¹⁷ | 1.199 |
| 64 | 101.75 | 0.476 | 5.49 × 10⁻¹⁷ | 0.660 |

Each time is one end-to-end native execution at two declared threads. Both runs at each size advance the identical initial condition for 16 timesteps. The small meshes reproduce the original method's large spatial error. [Case measurements and workflow IDs](results/m2c_spatial/04013e0b2e/results.json).

## Spatial convergence

The evolved helix reached **0.216% relative L1 magnetic-field error at 32³**, compared with 7.66% at 8³. The fitted spatial order was **2.57**. The separate 8³→16³ and 16³→32³ orders were 2.89 and 2.26. Both the registered minimum order of 1.8 and maximum finest error of 10% were met. The error at initialization decreased from 5.82% to 0.0561%. These measurements apply to this particular translating field and smooth separable deformation. [Full per-case results](results/m2c_spatial/04013e0b2e/results.json) · [Original comparison inputs](results/m2c_spatial/04013e0b2e/ladder.json).

| Cells | Steps, primary / half timestep | Final L1 error, primary | Final L1 error, half timestep | Native seconds, primary / half timestep | Peak child RSS, MiB, primary / half timestep |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 512 | 16 / 32 | 7.65559% | 7.65533% | 2.70 / 5.21 | 29 / 29 |
| 4,096 | 32 / 64 | 1.03379% | 1.03387% | 43.8 / 84.1 | 208 / 212 |
| 32,768 | 64 / 128 | 0.215881% | 0.215907% | 758 / 1,534 | 1,692 / 1,722 |

![Evolved and analytic vertical field compared on a 32³ moving mesh, with the signed error on a separate scale](results/m2c_spatial/04013e0b2e/field.png)

The three visible layers carry the actual final cell averages of the vertical magnetic field. The first two panels share a color scale. The third resolves the signed difference across the same cells. Each native benchmark reference value was checked against a separate implementation of the analytic moving-cell integral.

![Spatial magnetic-field errors and the RMS field difference when halving the timestep at each resolution](results/m2c_spatial/04013e0b2e/convergence.png)

Halving the timestep changed the final magnetic vector by 4.45 × 10⁻⁷, 1.90 × 10⁻⁷ and 7.88 × 10⁻⁸ in volume-weighted RMS code units at the three resolutions. These paired comparisons separate the measured timestep sensitivity from the larger absolute error against the analytic solution.

All six physical runs passed the configured mean, gas-budget, positive-state, geometric-conservation, projection-residual and magnetic-energy ledger checks. The largest relative geometric-conservation residual was 5.23 × 10⁻¹⁷. At 32³ and 64 steps the final divergence RMS values in code units were 0.00393 for the cell least-squares operator, 0.01054 for arithmetic face averaging and 0.00765 for the limited face reconstruction. The three diagnostics have distinct truncation errors. [8³ native outputs and reductions](results/m2c_spatial/04013e0b2e/level-8.tar.gz) · [16³ outputs](results/m2c_spatial/04013e0b2e/level-16.tar.gz) · [32³ outputs](results/m2c_spatial/04013e0b2e/level-32.tar.gz).

### Reproduce the measured ladder and figures

Within each original REANA workflow the release example took the field name, motion, total number of steps, boost index, planes per axis and thread count. For example, the primary 32³ command was `m2c-smooth-step advection deforming 64 0 32 2`. Each of the six workflows requested two CPUs and 8 GiB. The published archives include their native outputs, input hashes, timings and independent per-case reductions. A separate REANA job compared the field of each persistent cell across the two timestep choices. [Joint reduction receipt](results/m2c_spatial/04013e0b2e/reduction.json) · [Orders and paired field differences](results/m2c_spatial/04013e0b2e/summary.json).

```sh
data=docs/galaxy/results/m2c_spatial/04013e0b2e
python3 scripts/review_m2c_spatial_ladder.py --published "$data" /tmp/m2c-spatial.json
python3 scripts/plot_m2c_spatial.py /tmp/m2c-spatial.json /tmp/m2c-convergence.png
python3 scripts/plot_m2c_spatial_field.py "$data/level-32.tar.gz" /tmp/m2c-field.png
```
