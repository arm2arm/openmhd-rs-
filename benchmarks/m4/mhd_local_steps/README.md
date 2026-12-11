# Local MHD timestep validation

The [frozen design and acceptance matrix](FREEZE.md) applies to shared-memory
periodic fixed metrics and prescribed rigid C03 motion in its mesh-rest
chart. Deforming metrics need an analysis of the geometric conservation law
on each local interval. Remeshing, refinement and distributed bin exchange
also need separate qualification.

```sh
cargo build --release --locked -p mhd-vector-pot --example m2c-c03-initial
target/release/examples/m2c-c03-initial \
  --projected-initial-v1 --dual-energy-v1 --mhd-local-steps-v1 \
  evolve periodic-orszag-tang-v1 16 4 rigid-rest 0.0625 16
```

In local mode the cap count sets the initial macro cap. The integrator
chooses dyadic cell bins from the accepted CFL rates and publishes a new
scientific state when the hierarchy synchronizes. The `LOCAL_EVENT` records
include both midpoint evaluations and aligned commits. A retry can return
to the synchronized parent and replace a partial macro interval with a
shorter one. The `segment` and `resume` commands count these event records
and can checkpoint while some registers are still pending. The endpoint
snapshot uses the C03 mesh-rest chart, as required by the existing
rigid-frame remap.

The auxiliary origin update uses the two common-time bulk velocities.
The predicted endpoint bulk velocity comes directly from the shadow
conservative mass and momentum. Thermal closure and the location of the
auxiliary grid have no effect on that velocity. The constant gauge offset
at a partial event can be reconstructed from its synchronized parent and
integer tick.

## Reproduce the checks

- The [switch-off evidence](evidence/switch-off.json) compares the pinned
  main release and candidate via the established C03, C02 and M1 controls.
  It also records two dual-energy prefixes with the local flag omitted.
- `prepare_reana.py build DIRECTORY --revision REVISION` creates the
  pinned REANA workspace build. After a successful build, download its
  declared outputs to a directory and point
  `prepare_reana.py cases DIRECTORY --build BUILD_OUTPUTS` at the directory
  containing `build.json`. Submit each generated case directory as its own
  workflow. Download its result and trace archives into the matching case
  directory and pass the parent directory to `review_short.py`.
- `profile_mac.py` times the registered short blast and vortex. It uses
  three repetitions at each thread count, with both a steady solver timer
  and process wall time. The ordinary same-cap Heun control stops on a
  predictor or corrector CFL rejection. The supplemental global backoff
  mode starts each step with that same cap and CFL, then halves rejected
  attempts. The original C03 configuration is the finely capped reference.
- `review_scale.py` uses the pinned archived global traces and CT128
  endpoint for the 64³ vortex qualification. Enable the
  `moving-mesh/large-geometry-budget` Cargo feature for a 64³ build.
