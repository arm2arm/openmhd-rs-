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

The separate [magnetized pair](MAGNETIC.md) uses the same fixed mesh and impulse clock with a uniform guide field.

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

## Measured REANA results

The fixed `8³` pair at `t=0.125` passed all 18 numeric gates from
`0272d11d`. Both runs kept the magnetic field exactly zero. The separate
gas-kick regression passed. The two cases used the same Linux release
executable built from `64dd1b01c77c4847e86b03dbb3e61e0b944b77e0` with
Rust 1.85.1. [All gate values, limits and verdicts](evidence/20261211/verdict.json)

<!-- replay: python3 tables.py gas -->

| Diagnostic | Gravity | Control |
|---|---:|---:|
| Final core mass | 0.0402675801132 | 0.0378300754458 |
| Final core inward speed | 0.0527625927931 | 0 |
| Minimum density | 0.993037211777 | 1 |
| Minimum pressure | 0.0988431755147 | 0.1 |
| Maximum relative mass error | 2.91 × 10⁻¹⁵ | 0 |
| Maximum relative momentum error | 9.45 × 10⁻¹⁸ | 0 |
| Maximum relative gas-energy work error | 6.28 × 10⁻¹⁵ | 0 |
| Maximum relative L1 kick work error | 6.51 × 10⁻¹⁷ | 0 |

Gravity added 0.00243750466735 core mass, or 6.4433% over the control,
and 0.0527625927931 inward speed. The frozen floors were 1% and 0.02.
The initial inward acceleration was 0.416189446285, above the 0.15
floor. The uniform-density force was exactly zero. The gravity kicks
did 0.000691116036915 total work in code units.

| Workflow | REANA name | REANA UUID |
|---|---|---|
| Build and registration | `gas-blob-v1-build-20261211.1` | `39571571-4ee7-47b1-882d-62ad9fee6aea` |
| Gravity | `gas-blob-v1-20261211-gravity.1` | `f5777915-4cd8-448a-94dc-a480aeff7548` |
| Control | `gas-blob-v1-20261211-control.1` | `2b09e957-050c-4c08-84c1-e53f58a64504` |
| Kick regression | `gas-blob-v1-20261211-kick.1` | `0b6071b5-9a3e-442c-ad33-b0f1f05fbdeb` |

The build declared 2 CPUs and 4 GiB. The three leaves were submitted
concurrently with 1 CPU and 2 GiB declared per workflow and one thread
for Rayon, the regression harness and any threaded libraries. The leaves
reported a 2 GiB memory cgroup and `cpu.max = max 100000`, so the runtime
metadata confirms the memory limit and records no hard CPU quota.

The [build receipt](evidence/20261211/build/build.json) records the two
executable hashes, exact commands and uncompressed log hashes. The
[source snapshot](evidence/20261211/build/snapshot.json) maps the 285
selected inputs to the frozen Git commit. The [evidence directory](evidence/20261211)
contains the submitted specifications, job logs, raw stdout and stderr,
and runner receipts. Gzip files preserve the original bytes. To verify
and re-reduce the collected run from the repository root, use

```sh
evidence=benchmarks/gravity/gas-blob/evidence/20261211
(cd "$evidence" && shasum -c sha256.txt)
python3 benchmarks/gravity/gas-blob/check.py "$evidence/gravity/stdout.txt" "$evidence/control/stdout.txt" > /tmp/gas-blob-verdict.json
cmp "$evidence/verdict.json" /tmp/gas-blob-verdict.json
gzip -dc "$evidence/kick/stdout.txt.gz"
```
