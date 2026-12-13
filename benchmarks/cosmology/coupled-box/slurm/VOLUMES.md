# Consistent layer potentials on the stored trajectories

Use all 1,424 states and the [unchanged inputs](KICKS.md) from Newton
1719. This is a separate, plane-symmetric reference model. It replaces
the transverse lattice with uniform layers and includes the internal
binding energy of gas with finite width. The original force, energy
and positivity checks still apply to the real 3D runs.

Integrate the periodic [spline field](LAYERS.md) once more for the
potential. Remove its mean. A gas source or target adds one uniform
average in x. Keep particle layers at zero width. Include the same
source model for the force and potential at every point. A particle's
own constant potential has no effect on work as its mass is fixed.

The face potential F has point support in x. The mass derivative of
the gas energy is the full-cell average V. Require g = (F_left −
F_right)/h for gas layer width h. Require matching gas and particle
accelerations against the previously integrated layers, zero total
impulse and the discrete energy identity for transport, each to an
absolute tolerance of 10⁻¹⁰ in the registered code units. Check
potential derivatives, integral continuity and unequal-mass reciprocity
in Rust before replaying the histories. Use 96 single-threaded Newton
workers across two nodes. Preserve rejected attempts.

As in the [work experiment](../FACE_WORK.md), average a times each
potential over the two endpoints. For signed mass J moved from i to
j across their shared face, assign J(V_i − F) to i and J(F − V_j)
to j. Their sum must equal J(V_i − V_j). Use the same reconstructed
fluxes for a control splitting the total equally. Evaluate kinetic
work using the same volume forces for both allocations.

Keep the endpoint momenta, masses and measured gas transport fixed.
Evaluate the change of K/K₀ due to each alternative work term as in
[the original decomposition](KICKS.md). Count every plane, not only
the one with greatest losses in the original run. For each face-work
history compare the largest absolute cumulative source change across
planes at the early output and the minimum inferred K/K₀ through the
last accepted step. Require a smaller early maximum at both resolutions
at ε = 1/16 and positive inferred K at every accepted step for all
six experiments before considering a short active test. A pass of
this diagnostic cannot qualify an evolution. A failure identifies
a risk on the original histories, without establishing how a new
trajectory would evolve.
