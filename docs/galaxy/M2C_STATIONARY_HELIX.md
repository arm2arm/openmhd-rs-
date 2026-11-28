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
