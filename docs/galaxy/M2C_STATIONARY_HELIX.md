# Stationary magnetic field on a deforming periodic mesh

The smooth moving-MHD order study calls for a field stationary in the laboratory and a separately transported field on nonrigid meshes. This test keeps the prescribed mesh trajectories of the [translating helix](M2C_SPATIAL_REFINEMENT.md) and changes the material solution. The fluid is initially at rest. The magnetic field has two periods in the vertical direction. Mesh motion changes the cell averages even though the exact field at a fixed physical point is independent of time.

## Exact solution and observations

Use the unit periodic cube, density and pressure one, $\gamma=5/3$, $\mu_0=1$, zero mean magnetic field and amplitude $b=0.05$. For $\boldsymbol{k}=(1,1,2)$ let $\boldsymbol e=(1,-1,0)/\sqrt{2}$ and $\boldsymbol f=(1,1,-1)/\sqrt{3}$. The oriented basis has $\boldsymbol f=\hat{\boldsymbol k}\times\boldsymbol e$. At a laboratory position $\boldsymbol x$ use

$$
\phi=2\pi\boldsymbol k\cdot\boldsymbol x,\qquad
\boldsymbol B=b(\boldsymbol e\cos\phi+\boldsymbol f\sin\phi),\qquad
\boldsymbol A=-\frac{\boldsymbol B}{2\pi|\boldsymbol k|}.
$$

The curl of $\boldsymbol B$ is $-2\pi|\boldsymbol k|\boldsymbol B$, so the Lorentz force vanishes. Constant gas pressure, zero fluid velocity and zero cleaning scalar solve the ideal equations. The magnetic magnitude is constant. The initial cell total energy is its volume times $1/(\gamma-1)+b^2/2$. The analytic average of $\boldsymbol B$ in a rectangular Voronoi cell is its value at the geometric centroid multiplied by $\prod_j \mathrm{sinc}(\pi k_j h_j)$, using the actual cell widths $h_j$ and $\mathrm{sinc}(q)=\sin(q)/q$. The potential is sampled at each moving centroid. The formula applies separately at each observation time.

## Registered measurements

Use the nonlinear coupled periodic solver, the same moving-plane velocities at each resolution, final time 1/32, and 8³, 16³ and 32³ cells. Run the primary 16, 32 and 64 timesteps and separate half-timestep partners. Declare two CPU threads, 8 GiB and two hours per physical workflow. First compare the unchanged translating mode against its original output on 27 and 64 cells and run the native regressions from the new build. Retain the calibrated 8³ pair before progressing to the finer resolutions. Each case uses its own original workflow and immutable inputs.

Recompute cell centers, widths and the expected stationary three-component field from the input in a separate process. Check finite states, positive gas pressure, the shared-face conservation residual (at most $10^{-12}$), gas budgets (at most $10^{-10}$), the volume-weighted magnetic mean (at most $10^{-9}$ of the field scale), the true projection residual and the energy ledger as in the translating study. Report all three independent divergence operators. For the evolved magnetic field require a fitted spatial relative L1 order of at least 1.8 and a finest relative L1 error of at most 0.1. Report both adjacent orders and the change from halving the timestep.

Check the native initial momentum of every cell is zero. Initial potential samples separated by half a box in the vertical direction must agree within $10^{-12}$ of the analytic potential amplitude; check the amplitude itself to the same relative tolerance. A single vertical period would reverse those two vectors.

As a phase check, also measure the field error against the same harmonic translated at $(1,1/2,-1/4)$. At the common end time the wrong reference differs in phase by $-2\pi/32$. The separation of the two analytic field vectors relative to their magnitude is $2\sin(\pi/32)$ in every cell. The observed 32³ field must be closer to the stationary solution on both timestep choices. The temporal predictor, old endpoint comparison, coupled topology-change fluxes and blast/vortex benchmarks have their own gates in the [stage specification](MOVING_MHD_STAGE_SPEC.md).

## Measured laboratory-frame field

On the prescribed deforming mesh, the 32³ solution had **0.522% relative L1 magnetic-field error** against the stationary cell averages. Translating the reference at the other experiment’s fluid velocity increased that error to **19.6%**. The half-timestep run gave 0.522% and 19.6% for the same two comparisons. The test distinguishes a field at rest from a transported field on identical moving planes. [Case measurements and workflow identities](results/m2c_stationary/9a77e38fee/results.json).

| Cells | Steps, primary / half timestep | Final relative L1, primary | Final relative L1, half timestep | RMS field change on halving the timestep | Native seconds, primary / half timestep |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 512 | 16 / 32 | 35.4919% | 35.4918% | 9.94e-09 | 2.79 / 5.06 |
| 4,096 | 32 / 64 | 4.43529% | 4.43529% | 1.95e-08 | 43.1 / 88.5 |
| 32,768 | 64 / 128 | 0.52227% | 0.522274% | 1.55e-08 | 776 / 1.57e+03 |

The fitted final spatial order was **3.04**. The adjacent orders were 3.00 and 3.09. Both the registered order and finest-error gates passed. For the translating, single-vertical-period helix on the same grids the fitted order was 2.57 and its finest error was 0.216%. The two calculations use different exact solutions. [Three-grid comparison](results/m2c_stationary/9a77e38fee/summary.json) · [Translating field](M2C_SPATIAL_REFINEMENT.md#spatial-convergence).

![Evolved vertical magnetic field, stationary analytic cell averages and signed difference on three outer layers of the moving 32³ mesh](results/m2c_stationary/9a77e38fee/field.png)

The magnetic-field panels use the same physical scale. The difference panel has its own scale. The zero initial fluid velocity and the half-box vertical repetition of the potential were checked from the individual cell records on all six runs.

![Measured spatial field errors of the translating and stationary helices and their separate timestep sensitivity](results/m2c_stationary/9a77e38fee/comparison.png)

All six runs maintained positive gas density and pressure. The largest relative geometric-conservation residual was 5.23e-17, and the largest recorded gas-budget discrepancy was 1.41e-22. At 32³ and 64 steps, the final divergence RMS in code units was 0.009344 for the cell least-squares operator, 0.01492 for arithmetic face averaging and 0.01314 for limited face reconstruction. [Raw 8³ records](results/m2c_stationary/9a77e38fee/level-8.tar.gz) · [16³ records](results/m2c_stationary/9a77e38fee/level-16.tar.gz) · [32³ records](results/m2c_stationary/9a77e38fee/level-32.tar.gz).

Rust 1.85.1 built source `9a77e38` after formatting and strict Clippy. All 15 selected native controls passed. Two repeat translating runs at 27 and 64 cells reproduced the original all-pairs output within 6.3 × 10⁻¹⁷ in the compared floating-point columns. Each stationary run used two CPU threads and 8 GiB. A separate REANA reduction at each case independently reconstructed its analytic cell averages. The joint job paired all 32,768 persistent cells across the two finest outputs. [Build](results/m2c_stationary/9a77e38fee/build.tar.gz) · [Controls and original overlap records](results/m2c_stationary/9a77e38fee/overlap-and-controls.tar.gz) · [Joint reduction](results/m2c_stationary/9a77e38fee/reduction.json).

Replay the original six observations with

```sh
data=docs/galaxy/results/m2c_stationary/9a77e38fee
python3 scripts/review_m2c_spatial_ladder.py --published "$data" /tmp/m2c-stationary.json
python3 scripts/plot_m2c_spatial_field.py "$data/level-32.tar.gz" /tmp/m2c-stationary.png --field stationary
python3 scripts/plot_m2c_helix_comparison.py docs/galaxy/results/m2c_spatial/04013e0b2e "$data" /tmp/m2c-helices.png
```
