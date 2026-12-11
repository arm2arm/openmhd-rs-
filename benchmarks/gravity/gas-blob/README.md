# Periodic self-gravitating gas blob

This registration covers the fixed-box ideal-gas slice of issue #15 (M4 and
G2). It uses the existing 3D finite-volume reference and periodic particle-mesh
force. The numerical conditions and comparison limits are frozen in
[`registration.json`](registration.json).

Use code units with unit box length and unit ambient density, `G=1`,
double precision, and a fixed scale factor `a=1`. The two cases use the
same periodic `8³` cubic Voronoi mesh, default limited-linear face
reconstruction and Heun hydro update. Set `γ=5/3`, uniform pressure `0.1`,
and zero velocity, vector potential, cleaning field and mean magnetic
field. There are no collisionless masses. Center the blob at `(1/2,1/2,1/2)`
with density `1 + 2 max(0, 1 − (r/R)²)³` and `R=3/8`. Initialize cell
averages with tensor-product two-point Gauss quadrature. The density excess
smoothly joins the uniform ambient gas, and its diameter spans six cells.

At each synchronized timestep use a gravity half-kick, one full hydro
update, and a gravity half-kick. Deposit current cell masses at the fixed
cell centroids on an `8³` FFT mesh with matched CIC assignment and gather.
The existing force omits the zero Fourier mode, so the periodic source is
the density contrast against the box average. Use the evolved masses after
hydro to rebuild the force for the second half-kick. The next step can reuse
that force because the kick leaves the masses and positions fixed. The
control omits both kicks and evolves with the same fixed clock, 16 steps of
`1/128` to `t=1/8`.

## Frozen checks

- On the gravity case's mesh, a separate uniform mass calculation has
  maximum acceleration norm at most `1e-12`. In the initial blob, the
  mass-weighted inward acceleration in the fixed core is at least `0.15`.
  The existing analytic force-sign reference is
  [`periodic_poisson_matches_oblique_fourier_force`](../../../crates/cosmology/tests/periodic_box.rs).
- All stored gas states are finite with positive density and pressure,
  including the hydro predictor. The magnetic field stays exactly zero.
- In each case measure maximum absolute mass drift divided by initial mass
  and momentum drift norm divided by `M0 sqrt(γ p0 / ρ_background)`, from
  initialization through the hydro endpoints and kicks.
- For a kick of duration `h`, change momentum by `m g h` and gas total
  energy by the corresponding change in kinetic energy at fixed mass.
  Independently compute work from `m h g · (v_before + v_after)/2`.
  Gate the maximum cellwise L1 kick energy-work residual divided by initial
  gas energy. Gate the maximum box energy drift after subtracting
  cumulative work, on the same scale. The control accumulates zero work.
- Define the core by fixed cell centroids with `r < 3/16`. Measure its mass
  and mass-weighted inward speed `−Σ m (v · r̂) / Σ m`. At the endpoint the
  control must retain its initial core mass and zero core speed within the
  registered tolerances. The gravity case must gain at least 1% in core
  mass and 0.02 in inward speed relative to the matched endpoint.

The compression and speed floors resolve a physical response above contact
advection and roundoff in the matched stationary control. The budget limits
use the finite-volume reference's relative conservation scale. This packet
does not establish convergence, isolated collapse, magnetic amplification,
or a total gas-plus-gravitational energy invariant.

## Reproduce

Build the example from the pinned source with the workspace toolchain.
The registration preflight runs no evolution.

```sh
cargo build --locked --release -p cosmology --example gas-blob
target/release/examples/gas-blob --registration | python3 benchmarks/gravity/gas-blob/check.py
```

In the authorized REANA campaign, run the two case commands as separate
one-CPU workflows with 2 GiB of memory each, using the same verified
executable. Keep stdout, stderr, exit status, source and binary hashes, and
runner metadata for both. The gas-kick test exercises atomic rejection
and an accepted uniform acceleration, then takes a hydro step with the
source-adjusted conservation target.

```sh
target/release/examples/gas-blob gravity > gravity.txt
target/release/examples/gas-blob control > control.txt
cargo test --locked --release -p cosmology --example gas-blob -- --ignored gas_kick_is_atomic_and_preserves_thermal_state
```

Compare the two outputs after successful runs. The reducer reports the
actual value, frozen limit and verdict for every numeric gate. A solver
failure exits with the step and error, and the reducer rejects incomplete
output. The Rust executable checks exact zero magnetic field and finite,
positive gas through initial, kick, predictor and corrector states.

```sh
python3 benchmarks/gravity/gas-blob/check.py gravity.txt control.txt > verdict.json
```

The two formal evolutions and the gas-kick test are pending an authorized
REANA run.
