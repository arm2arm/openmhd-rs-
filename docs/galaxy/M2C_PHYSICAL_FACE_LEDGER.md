# Physical fluxes on accepted 3D Heun steps

For a canonical periodic Voronoi face, the old and Euler-predicted Riemann solves already supply area-weighted rates for mass, three momenta, total energy and three components of the completed induction flux. Positive flux leaves the canonical left owner. The opt-in `PeriodicMhd3::step_with_face_ledger` retains those two actual samples and both polygon areas. It publishes a ledger after the corrector, new state and timestep checks succeed. The accepted smooth-path solver continues to check the face keys and reconstruction supports before advancing. [Stage and exchange equations](MOVING_MHD_STAGE_SPEC.md#9-operational-limited-topologyexchange-controller).

## Integrating a comparison bin

Let the two sampled rates of one component be $a,b$ over the step of duration $h$. Use the straight line through those values. A bin uses its interpolated endpoint rates $u,v$ and width $\Delta$. Its signed exchange is $\Delta(u+v)/2$. When the rates have opposite signs, the two absolute triangular areas sum to

$$
J_{\mathrm{net}}=\frac{\Delta}{2}\frac{|u|^2+|v|^2}{|u|+|v|}.
$$

For a common sign the absolute exposure equals the magnitude of the signed exchange. The implementation scales by the larger endpoint magnitude before squaring. It integrates area with its own trapezoid. An absent face key has zero area and physical exchange in that step. Bins spanning multiple steps are split at the actual accepted boundaries and summed in time order with compensated arithmetic. The in-memory geometry epochs verify continuity of a single trajectory.

The full-step geometric-conservation contribution is produced independently by applying the same shared sweep to zero physical flux. Its signed swept-volume correction and eight conserved exchanges are recorded separately for each key. The physical record supports signed net exchange, absolute net exchange and integrated area. A pointwise surface absolute-flux diagnostic requires a spatial flux distribution. [Definitions of the candidate and reference exposures](MOVING_MHD_STAGE_SPEC.md#9-operational-limited-topologyexchange-controller).

## Registered controls

Use the periodic 27-cell product lattice, code units with magnetic permeability one, and the existing uniform MHD fixture with $\gamma=5/3$. With $h=1/256$ the analytic mass rate on each plane is area times density times the difference between the fluid and bisector normal speeds. Check both stages at their actual geometry, including periodic images. Reconstruct all eight corrected exchanges from the independently measured physical and geometric terms to $2\times10^{-16}$ absolute code units. Require an actual swept-volume correction above $10^{-13}$ and byte-identical accepted state with and without recording.

Two successive steps with a nonuniform vector potential independently scatter the eight measured face exchanges to each owner. Require changing predicted induction and a maximum absolute error below $5\times10^{-14}$ in both the five conserved gas integrals and the three volume-integrated induction targets. Additional controls check opposite-sign triangles, large finite rates, smaller bins straddling unequal steps, absent periodic images, invalid times, rejected-step rollback, and rejection of mixed histories after restart. Run one selected Rust test per REANA workflow against a hash-identified binary, following format, strict Clippy and build. These controls concern smooth accepted paths. A topology-changing candidate must still supply its own event controller, actual interior stage samples, and independent physical comparisons.
