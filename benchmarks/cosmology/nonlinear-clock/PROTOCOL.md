# A fixed-force clock comparison for C1

Registered before the Newton runs on 13 December 2026 UTC. This is a
short restart comparison for [#66](https://github.com/arm2arm/openmhd-rs-/issues/66).
The [full matched-box failure](../../../docs/C1_PERIODIC_DARK_MATTER.md)
remains a separate decision.

Use the original nonlinear 64³ particle window, input hash, physical
units, output epoch, trained limits and adaptive parameters in the
[frozen plan](../gravity_time_bins_validation.json). Box length is
100 comoving Mpc/h, periodic, TSC assignment and a 512³ force grid with
comoving spline softening 0.01 Mpc/h. No gas. Compare in order of particle
ID with nearest-image coordinate differences and peculiar velocities.

Run the shared reference (61 intervals) and both adaptive cases (16 and
31 common PM intervals) with the original eight threads per calculation.
Each adaptive interval must have more than one occupied bin. Require
the two original RMS limits on the finer adaptive run and strictly
smaller RMS errors than in the coarse adaptive run. Also run the
previous shared limits Δ ln a = 0.01, 0.005 and 0.0025 (2, 4 and 8
intervals). Report their endpoint errors with the same metrics. These
three diagnostic rows are for context and do not enter the adaptive
decision. Report net momentum change normalized by the initial sum of
the lengths of the mass-weighted momenta and require it below 1e-10.

Build the reference at 7cb8b2f6f0, already checked on REANA. Run the
release cosmology library, periodic box and CLI tests on the compute
node before the calculations. Run the six independent cases concurrently
with disjoint groups of eight cores. Use the same allocation layout and
pinned inputs for the optimized comparison. Require exact endpoint CSV
and block-clock hashes relative to the reference for a change limited
to scheduling or data movement. Compare elapsed time within the same
case, excluding the build. Retain all errors. This is a performance
comparison under shared memory pressure, not a speedup guarantee.

Stop further escalation upon a missing or invalid input, changed particle
identity, nonfinite value, backward clock, missed endpoint or failed
registered gate. No full box or larger grid follows automatically.
