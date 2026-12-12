# C1 planar collapse check

Pre-run plan, 12 December 2026 UTC. This is a reduced collisionless
experiment. The new `cosmology-box --planar-pm` selects just the z-invariant
modes of the usual cosmological PM equations. Each particle represents a
column, uniform along z, with its mass integrated over the periodic length L.
The emitted z and q_z are zero. With the FFT normalization of the Rust
solver the mass coefficient remains 4πG/L³. Use the existing three-dimensional
expansion law and synchronized kick–drift–kick step. This models neither a
razor-thin sheet in vacuum nor a projected realization of 3D initial conditions.
See [Bagla et al.](https://arxiv.org/abs/astro-ph/9707330) for the
distinction between possible 2D cosmologies.

* Periodic 50 × 50 comoving Mpc/h, 64² equal-mass columns initially on
  a half-cell lattice, 64² cloud-in-cell (CIC) force mesh, f64. Set Ωm = 0.3,
  ΩΛ = 0.7, H0 = G = 1 in code units. The time unit is H0⁻¹, the velocity
  unit is 100 km/s and the mass unit is H0² (Mpc/h)³ / G. Box mass
  3 Ωm L³ / (8π). There is no gas component.
* Start at z = 49. Use Zel'dovich displacements s with −div s = δ_linear
  at z = 0. Set x = Q + D s and v_pec = a H f D s where D(1) = 1,
  f = d ln D / d ln a from the [matter-plus-Λ growth integral](https://academic.oup.com/mnras/article/322/2/419/963632).
  Evolve to z = 0 with self-gravity recomputed at every step.
* Uniform control, longitudinal fundamental with final linear amplitude
  0.01, and a synthetic Gaussian field with seed 20261212. For the latter
  use integer wavevectors of norm 1–16 and power proportional to
  (1 + n²)^−0.65 exp[−(n/12)⁴], normalized to final linear RMS 2.4.
  This spectrum deliberately drives shell crossing. No transfer function,
  observational normalization, magnetic field, adaptive gas mesh, tree
  correction or individual timesteps enter this test.
* Compare three runs of the identical random field at maximum Δ ln a
  of 0.02, 0.01 and 0.005. Show the finest run. Include a separate 128²
  particle and mesh resolution check with the same modes, phases and
  epochs at 0.005. Deposit each final snapshot onto a common 64² mesh
  for comparison. Report resolution sensitivity even if it is large.
* Require agreement between planar forces and explicitly stacked 3D
  layers on 7, 8 and 32 meshes, zero out-of-plane motion, stable IDs,
  periodic coordinates, finite values, relative mass error ≤ 10⁻¹² and
  mean specific canonical momentum / (L H0) ≤ 10⁻¹². Uniform drift
  must stay below 10⁻¹¹ L. Require the fundamental amplitude at z = 0
  within 2% of linear theory. For the random field require no initial
  folds, final folds, a final peak above 5 times the mean, and a change
  in density modes 0 < |n| ≤ 8 below 1% (relative L2, finer two clocks)
  that decreases with timestep. These are demonstration checks only.
* A fold is a triangle of the initially oriented particle lattice with
  negative final signed area, using shortest periodic edge differences.
  Report a count out of 8192 triangles, not a halo count or collapsed
  mass fraction. Check edge lengths for periodic ambiguity. Report CIC
  density peaks at their measurement scale.

Run each case in a separate REANA workflow after the Rust preflight.
Keep all outcomes, initial conditions, code revision and receipts.
