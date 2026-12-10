# Stationary sweep prototype

The [historical patch](dual-energy.patch) records the dual-energy prototype
from local commits `adac694c` and `01ff8abe`. It reused Euler and Heun sweep
data when the geometry was stationary and the face volume fluxes were zero.

The active solver already incorporates this idea through
[34dd6d8a](https://github.com/arm2arm/openmhd-rs-/commit/34dd6d8a56c7c6b420d47ec5c6b136e596a7a65a).
Its cache belongs to the solver, checks the mesh epoch, and retains the
timestep key when necessary. The regression
`still_stationary_sweeps_are_reused_across_changing_dt_with_rebuilt_bytes`
compares reuse with rebuilding on an irregular static mesh.

For source comparison, the patch applies to
`ddfffaa72e6fdc9adcab8aa1825e704277d493cc` in a separate checkout. It
reproduces the original research version of `moving3.rs` byte for byte.
The SHA-256 of the patch is
`ae4ca4037051c6adc35356d66328542319b29acab2fc71b55a9d5b309cf02832`.
Keep the current cache for production runs.
