# Local timesteps through changing 3D Voronoi contacts

13 December 2026 UTC. Registration before the first measurement. This is
a project integration experiment with periodic total-energy ideal MHD,
binary64, gamma 5/3 and unit box, permeability and code units. It is
separate from the original C01, C02, C03 and M4 acceptance records.

Use the locked Rust 1.85.1 `topology-clocks` example. The arguments are
path, field, frame and number of worker threads. Keep each case separate.
The 27 generators use the tensor product of 1/8, 7/16 and 13/16 on each
axis. The middle x column requests half the nominal interval H = 1/256.
The magnetic background is (1/4, −1/8, 1/2). Uniform gas has unit pressure
and density. The wave adds a y-dependent perturbation to density, pressure,
velocity, vector potential and cleaning scalar. It compares resolutions of
the same initial data, without assuming an exact wave solution.

1. For the smooth control retain all generator positions. For birth and
   death, move the central generator along x at 1/8, with grid alignment at
   the beginning or end. For cross and shear, align at 3H/8. Shear moves
   the entire middle y layer. Require actual births and/or deaths in
   each of the three recorded branches, with mixed faces, deferred gas
   and fewer commits than on the shared clock.
2. Keep the existing level 8, 9 and 10 guards, physical face and endpoint
   comparisons (1e−4), finest relative sweep bound (1e−4), positive gas,
   volume closure (1e−12), mean field and solve limits (1e−9). For
   every stage endpoint independently scatter both physical samples and
   the geometric exchange. Require the predicted and pending gas integrals
   within 1e−10 of the corresponding box scales. Require the uniform
   primitive errors below 1e−10 and the final checkpoint to restart
   byte exactly. A failure leaves the previously synchronized state intact.
3. After the controls, compare wave and boosted wave. Add (1/4, −1/8, 1/16)
   to both gas and mesh, undo it on the final gas and measure the largest
   absolute component change of the primitive fields, target 1e−8.
   Report the maximum absolute cell linear least-squares divergence and
   the two oriented face-sum divergences (arithmetic and limited) divided
   by volume. Retain all failures and separate every source revision.

The event solver uses the complete certified positive-contact catalogue
to apply the 2:1 neighbour limiter. On each refinement branch the fastest
nominal bin follows that branch's dyadic mesh plus all guard knots.
Slower owners close at the corresponding powers of two. Face quadrature,
geometric corrections and the screened magnetic correction share the
guarded grid. Inactive owners use committed gas plus pending transfers
and their own start derivative for raw potential and cleaning. They
apply the trapezoidal derivative correction when due. This is a
correctness-first comparison with all faces evaluated at every guard.
Only a synchronized parent can open an event. No in-flight flux is
converted to a new face index. Cell insertion and retirement remain
separate operations between windows.
