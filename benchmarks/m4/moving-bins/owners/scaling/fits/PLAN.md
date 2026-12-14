# Rank-local quadratic fits on intermediate moving epochs

14 December 2026 UTC · [Scaling reference](../README.md) · [Issue 10](https://github.com/arm2arm/openmhd-rs-/issues/10)

The 16³ wave took 26.81 s in geometry on 16 single-worker ranks,
compared with 6.84 s on two ranks of eight. Each rank still built
every static quadratic fit at every tick. Restrict the transient
coefficients where the accepted parent supplies a fixed topological
stencil. Preserve all global IDs, periodic images, conservative exchanges,
face order, ownership, pressure choices, clocks and solver tolerances.

* Include owned cells, both rings needed for the limited donor slope,
  local face-solve endpoints and every stencil that contributes to an
  owned transpose column. Check each rebuilt fit against the parent's
  ordered sample keys, ring selection and owner ordinals. Keep each
  image distinct even when owners coincide. Accept empty local sets.
  Reject changed support before communicating predictions.
* Preserve dense operators on synchronized states, unsupported magnetic
  and donor methods and possible spectral solves. Keep the existing
  mode available. Report fit counts, advance times, memory, traffic and
  scientific identity separately. The complete geometry, linear fits
  and rollback state still reside on each rank.
* On nnewl2 build and test before launching independent cases. Compare
  the serial and two opt-in MPI paths on the switching wave. Run the
  8³ control before 16³. Compare at least four and eight ranks on
  two nodes with the same core count. Use three trials for the 16³
  comparisons. Include a small irregular Lloyd control and a pending
  restart on a changed rank count. Check an empty assignment, a damaged
  input and retry without changing the saved parent.
* Require identical physical ticks and native checkpoints for a common
  build, positive gas density and pressure, zero trial rejection,
  GCL error ≤ 1e-12, maximum absolute budget error ≤ 1e-10 and
  projection residual ≤ 1e-9. Compare the three synchronized divergence
  traces of the wave at every common state. Record unchanged or slower
  results. Keep timings out of physical acceptance.
