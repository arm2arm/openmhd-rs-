# Nonconstant gauge qualification for periodic moving MHD

The paired runs start with uniform gas and guide field
$\overline{\mathbf B}=(1,1,1)/(2\sqrt{3})$. Both use the same
conserved gas integrals, auxiliary reference velocity, generator
trajectories and timestep. The gradient run samples the following
periodic gauge at the actual initial cell centroids.

$$
\delta\mathbf A(\mathbf x,0)=a_0\widehat{\mathbf k}\cos(\mathbf k\cdot\mathbf x),
\qquad \delta\phi(\mathbf x,0)=0,
\qquad a_0=1/64.
$$

This is the gradient of $a_0\sin(\mathbf k\cdot\mathbf x)/|\mathbf k|$.
The continuous physical field is the same in both runs. The discrete
curl of those centroid samples is measured directly against the
unperturbed native solution at equal cell identities and times.
The predictor and corrector exercise the default reevaluated cleaning
source and measure magnetic mean, geometric conservation, projection
and positivity. [Periodic S6–S8 and gauge refinement](MOVING_MHD_STAGE_SPEC.md).

## Registered runs

| Motion | Planes per axis | Heun intervals | Fourier indices |
| --- | --- | --- | --- |
| Comoving centered cube | 8 | 8 | $1,1,1$ |
| Deforming periodic product grid | 4, 8, 16 | 4, 8, 16 | $1,1,2$ |

Each row and resolution produces a control and a gradient run. The gas
velocity is $(1,1/2,-1/4)$, the initial density and pressure are 1,
$\gamma=5/3$, cube side is 1 and the final time is $1/32$. The deformation
uses the prescribed planes in the existing smooth-step fixture.
[Native fixture](../../crates/mhd-vector-pot/examples/m2c-smooth-step.rs).

On the centered comoving mesh $h=1/n$, the symmetric, equal-weight
axial fit gives the discrete wavenumber
$k_h=\sqrt{3}\sin(2\pi/n)/h$. In the comoving chart the longitudinal
potential amplitude $a$ multiplies the cosine and the cleaning amplitude
$p_\phi$ multiplies the sine. With $c_s^2=5/3$ and
$r=h(3/(4\pi))^{1/3}$, the independent Heun comparator advances

$$
\dot a=k_h p_\phi,\qquad
\dot p_\phi=-c_s^2 k_h a-0.15\,(c_s/r) p_\phi.
$$

The centered-cube gates are a $10^{-8}$ maximum error for the two modal
fields scaled by $a_0$ and $a_0c_s$, respectively, and a $10^{-9}$
maximum magnetic difference scaled by $|\overline{\mathbf B}|$.
The initial gradient amplitude and the generated cleaning scalar are
measured separately.

## Deforming refinement and physical checks

The deforming cases measure $\sum_i V_i |\delta\mathbf B_i|/
|\overline{\mathbf B}|$ at the initial and final times on the unit torus.
The unequal wave components and varying cell widths exercise a
nonzero discrete longitudinal-gradient defect. Both errors must
decrease at each refinement. The three-grid fitted order must reach
1.8 and the finest errors must be at most 2% of the guide field.

For each native run require positive density and pressure,
normalized endpoint gas-budget error at most $10^{-10}$, stage mean
error at most $10^{-9}$, geometric conservation residual at most
$10^{-12}$ and projection residual at most $10^{-9}$. The pair also
requires matching initial and final mesh coordinates, volumes and
accepted stage clocks. Record the three numerical divergence diagnostics
and the full potential and cleaning state as separate measurements.
These cases cover prescribed motion on periodic product grids. The
general topology-changing gauge qualification uses additional geometry
and face-exchange gates.

## Quarter-timestep repeat and finer deforming ladder

The original eight runs reached their initial snapshots and stopped at
the old-stage CFL guard. The initial deforming errors at $4^3$, $8^3$
and $16^3$ were 2.063%, 1.628% and 0.271% of the guide field. The
three-grid order was 1.46, below 1.8. The $4^3$ mesh samples the
second vertical harmonic at its Nyquist frequency. The comoving
initial magnetic difference was $6.11\times10^{-17}$ in relative
$L_1$.
[Original build, CFL refusals and initial field measurements](../../tests/reference/m2c_nonconstant_gauge/quarter-timestep-20261206/original-cfl-failures.json).

The separately registered repeat uses $4n$ intervals over the same
physical time $1/32$. It uses the original Rust executable and
prescribed motions. It retains the $8^3$ centered test and uses
$8^3$, $16^3$ and $32^3$ for the deforming ladder. Before the
$32^3$ evolution, two initial-snapshot controls request one step of
size $1/32$ and require the old-stage CFL guard to reject it after
the complete snapshots. The initial-only reduction applies the
monotonicity, order and finest-error gates to the finer ladder.
The $32^3$ evolution requires that initial check to pass. The final
reduction applies the physical and gauge gates to all completed runs.
