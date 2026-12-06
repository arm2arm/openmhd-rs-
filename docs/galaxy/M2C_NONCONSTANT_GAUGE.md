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

The initial centered-cube comparator used the six-neighbour linear
symbol $k_h=\sqrt{3}\sin(2\pi/n)/h$ with $h=1/n$.
In the comoving chart the longitudinal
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

## Quadratic cleaning symbol

The original six-neighbour reference gave normalized errors of 0.0294 in
the potential and 0.0801 in the cleaning scalar on the completed
comoving pair. The magnetic difference was below $2\times10^{-16}$
of the guide field. The default topological curl supplies the
two-ring quadratic fit to both raw gradients in the cleaning update.
The fit uses offsets $\mathbf j$ with $0<|\mathbf j|_1\le2$ and weights
$1/|\mathbf j|_2$ in grid units. [Fit neighbourhood](../../crates/moving-mesh/src/three_d/operator_mesh.rs) · [Fit weights](../../crates/moving-mesh/src/three_d/fit/mod.rs) · [Cleaning update](../../crates/mhd-vector-pot/src/moving3/stage.rs).

Cubic symmetry decouples the three first derivatives from each other
and from the constant and quadratic terms. For $\theta=2\pi/n$ and
the equal-wave mode, each derivative has coefficient
$\sum_{\mathbf j} j_x\sin((j_x+j_y+j_z)\theta)/|\mathbf j|_2$
divided by $h\sum_{\mathbf j}j_x^2/|\mathbf j|_2$.
The axial first and second neighbours give $2\sin\theta$ and
$2\sin(2\theta)$ in the numerator. The two diagonal planes containing
the differentiated axis add $2\sqrt{2}\sin(2\theta)$. The corrected
longitudinal symbol is

$$
k_h=\frac{\sqrt{3}}{h}
\frac{2\sin\theta+(2+2\sqrt{2})\sin(2\theta)}
{6+4\sqrt{2}}.
$$

This gives $k_h=7.420575474010507$ for $n=8$. Substitution in the same
Heun recurrence gives normalized errors of $5.21\times10^{-16}$
and $4.94\times10^{-16}$ in the saved potential and cleaning scalar.
The corrected reducer applies the registered tolerances to the
complete retained cohort.
[Initial-data gate and retained small-run outputs](../../tests/reference/m2c_nonconstant_gauge/quarter-timestep-20261206/initial-and-small-native-evidence.json) · [Independent symbol calculation](../../tests/reference/m2c_nonconstant_gauge/quarter-timestep-20261206/cubic-reference-correction.json).

## Completed product-grid diagnostics

All eight native solvers completed the quarter-timestep campaign. The
launcher failed after each solver exit when it tried to hash an in-memory
initial snapshot as a file. Audit 988 verified all eight original raw
outputs and the independently retained initial bytes. Its reduction
stopped at the exact auxiliary-origin comparison. Review 989 then found
the expected absence of that completed reduction. Review 997 measured
the remaining gates on the same bytes and retained the failed exact
origin criterion.
[Complete input and original failure receipts](../../tests/reference/m2c_nonconstant_gauge/quarter-timestep-20261206/complete-frame-input-evidence.json).

| Deforming grid | Initial relative $L_1$ field difference | Final relative $L_1$ field difference | Lifted auxiliary-origin difference |
| --- | --- | --- | --- |
| $8^3$ | 1.628% | 1.561% | $7.32\times10^{-11}$ |
| $16^3$ | 0.271% | 0.291% | $1.66\times10^{-12}$ |
| $32^3$ | 0.0391% | 0.0603% | $5.97\times10^{-14}$ |

Both spatial ladders passed the 1.8 order and 2% finest-error limits.
The initial and final fitted orders were 2.689 and 2.348. Every run
passed conservation, mean field, geometric conservation, projection
and positivity. The comoving pair passed the quadratic cleaning
comparison and its maximum magnetic difference was $1.93\times10^{-16}$
of the guide field. The constant offset matched exactly in all four
pairs. The three deforming pairs had different final auxiliary
origins and the original combined verdict remains failed.
[Independent reduction and complete archive identities](../../tests/reference/m2c_nonconstant_gauge/quarter-timestep-20261206/complete-frame-diagnostics.json) · [Archive receipt](../../tests/reference/m2c_nonconstant_gauge/quarter-timestep-20261206/complete-frame-archive.json).

The periodic S9 origin advances with the volume-weighted gas velocity.
Equal conserved momentum and prescribed generator motion can coexist
with different volume-weighted velocities. An S9 qualification
requires evidence of both origin updates on the actual old and
predictor states, including winding at the periodic seam.
[Periodic auxiliary stage rules](MOVING_MHD_STAGE_SPEC.md#5-auxiliary-stages-origins-and-caches).

## Registered S9 auxiliary-origin replay

Repeat the same eight quarter-timestep cases with the benchmark-only
`--origin-audit` argument. The run emits the wrapped origin and winding
before the interval, after the predictor and after the committed
corrector. It computes the two volume-weighted velocity means directly
from the cell masses and momenta on the old and predictor geometries,
using compensated sums independent of the stage closure's primitive
velocity reduction.

The replay requires byte identity with each original solver output
after removal of the new origin records. This binds the physical and
field gates to the same numerical results. The reducer checks every
origin increment on the lift, matching one full interval of the old
mean in the predictor and the trapezoidal mean in the corrector. The
terminal origin must equal the original gauge receipt. The constant
offset must match exactly between the paired runs.

For each coordinate let $M$ be the volume-weighted absolute speed
for the predictor and the average of those absolute speeds for the
corrector. Let $u=2^{-53}$ be binary64 unit roundoff and
$\gamma=(N+16)u/[1-(N+16)u]$ with $N$ cells. The absolute bound on the
lifted increment error is

$$
4\gamma\,\Delta t M + 8u\max(1,|\Delta o_{\rm expected}|).
$$

The first term covers the numerator, denominator and division errors
in the two mean reductions. The second covers the lifted translation,
including unit-box wrapping and the comparison arithmetic. The
negative controls double a predictor shift and remove a winding. Both
must fail the same bound. The exact-origin result remains recorded
independently of the S9 replay.

## Measured S9 outcome

The corrected Slurm build 999 passed formatting, strict Clippy, the
release build, the constant-gauge control and all four origin-review
controls. Jobs 1000–1007 passed the eight instrumented cases, and
review 1008 verified the complete cohort. Removing the origin rows
reproduced the exact original native bytes in every case.

The 512 Heun steps supplied 1,024 lifted origin updates. The largest
predictor and corrector residuals were $5.58\times10^{-17}$ and
$5.55\times10^{-17}$, respectively. Neither exceeded 5.9% of its
roundoff bound. This qualifies the nonconstant-gauge field and
cleaning checks with the S9 stage origin on the registered comoving
and deforming periodic product grids. The earlier exact-origin
comparison failed on the three deforming grids.
[Complete S9 report](../../tests/reference/m2c_nonconstant_gauge/quarter-timestep-20261206/s9-origin-replay.json) · [Executable, Slurm and raw-output receipts](../../tests/reference/m2c_nonconstant_gauge/quarter-timestep-20261206/s9-origin-replay-receipt.json).
