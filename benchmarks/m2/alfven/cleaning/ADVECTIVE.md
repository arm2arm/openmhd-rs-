# Advective gauge rates on the irregular B01 trajectories

Registered 15 December 2026 UTC before running the rate recorder.
Use the [scalar replay](PLAN.md) and [moving auxiliary grid](ORIGIN.md)
inputs and conventions. Start with all six W40 windows, from 39 T/128
to 40 T/128 in the periodic unit cube. These have archived original
checkpoints and independent velocity histories. Stop on a failed build,
test, identity check, incomplete trace or numerical bound. Keep failures.
Use the rounded unit chart, Rust 1.85.1 in release mode, four Rayon
threads per run, 12 GiB and one BLAS thread. Keep the two wave families,
three boosts, 512 cells and full level-eight clock per window.

Repeat the canonical checkpoint migration and require the complete
native output and accepted checkpoint to match after the two approved
identity substitutions. The predictor stream must match the earlier
scalar campaign byte for byte. Add a separate opt-in file for this
check. Evaluate the opening rates on the outgoing geometry and the
predictor on the incoming geometry. Check the replay against cached
opening rates and the predictor field against its reconstructed curl.
Keep the original initial data, solver, step selection and tolerances.

At both stages on every interval and every cell, use binary64, code
units, γ = 5/3 and unit magnetic permeability. Independently reconstruct

- the auxiliary origin from the volume means and actual interval lengths,
  including the Euler displacement for the predictor and signed winding,
- the volume-weighted periodic cubic B-spline deposition onto the 4³
  auxiliary grid and velocity and Jacobian at each volume centroid,
  evaluating tensor products of four-point cubic cardinal interpolants
  directly instead of building corner derivative jets,
- the scalar gradient by an SVD of the weighted periodic quadratic fit
  in the [scalar replay](PLAN.md),
- the guide source ∇φ + (u − v_ref) × B₀ and the signed distortion
  −(∇u)ᵀ A with (∇u)ᵢⱼ = ∂ⱼ uᵢ. Use B₀ = (1,2,3)/√14 and
  v_ref equal to the boost plus B₀ for standing waves or the boost
  for travelling waves.

Require exact owner, clock, origin and winding matches. Bound the maximum
absolute component error in velocity, guide source, signed distortion,
raw rate and updated potential by 2e−13 each, following the small
deforming controls. Use 2e−12 for the Jacobian, allowing for grid
spacing 1/4 and differentiation of the boosted velocity. Require all
values finite. Use the recorded electromotive and donor terms and the
replayed screened corrections. For a raw rate R and increments Z₀
at Δt and Z* at Δt/2, check both A* = A₀ + Δt R₀ + Z₀ and
A₁ = A₀ + Δt (R₀ + R*)/2 + Z₀/2 + Z*. Measure sensitivity to dropping
∇φ, reversing the distortion sign, transposing the velocity derivative
and omitting the reference velocity. Report each control separately.
In the rest frame the reference can be parallel to the guide field.

This isolates advective gauge terms and their assembly in the evolved
potential. It reuses the physical face fluxes, transport donor and
screening solve. Independent validation of those quantities, full-period
coverage and the magnetic accuracy gates remain separate.

## Repeat one trajectory

Build the example from `574a2d7805e4c27ea01bf6b3aaf247f452dfd903` with the locked
Rust toolchain. The recorder is opt-in. The original executable and
the replay build have distinct identities. For comparison, the
[existing migration and verification procedure](PLAN.md) accounts
for the identities and seals while preserving state and clock words.

Use the current repository for the Python commands and the driver
from that build. Python 3.10+ and NumPy are required for per-cell
reconstruction. The reduction of archived maxima needs only the Python
standard library. Run each trajectory in a separate fresh directory.
The compressed input contains the five original checkpoints in order,
from W36 to W40. The fourth checkpoint starts this run.

```bash
set -euo pipefail
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
d=benchmarks/m2/alfven/cleaning
p=tests/reference/m2c_oblique_wave
driver=target/release/examples/m2c-alfven
label=standing-1
work=$(mktemp -d)
mkdir "$work/inputs"
gzip -dc "$p/b01-cleaning-w36-20261214/catalog.txt.gz" > "$work/inputs/catalog.txt"
python3 -B - "$p/b01-origins-w40-20261215/$label.bin.gz" "$work" <<'PY'
import gzip, sys
from pathlib import Path
body = gzip.decompress(Path(sys.argv[1]).read_bytes())
if len(body) != 5*82500:
    raise ValueError("unexpected restart inventory")
(Path(sys.argv[2])/"inputs/parent.bin").write_bytes(body[-165000:-82500])
PY
python3 -B "$d/test_advective.py" -v
OPENMHD_B01_GAUGE_RATES=gauge.txt python3 -B "$d/replay.py" "$driver" \
    "$p/b01-cleaning-w40-20261215/40/cases.json" "$label" "$work/inputs" "$work/run"
python3 -B "$d/check_advective.py" "$work/run" "$label" "$driver" "$work/report.json.gz"
```

The build command on the specified revision is
`cargo build --locked --release -p mhd-vector-pot --features rounded-unit-periodic-chart --example m2c-alfven`.
Use the same labels with indices 0, 1 and 2 for standing and travelling
waves. The rate file contains owner-ordered binary64 words in hexadecimal.
Each row gives three velocity components, nine Jacobian entries in
component-major order, then six triples for guide plus cleaning, signed
distortion, electromotive source, transport, total raw rate and screened
increment. The output path must be unused. Partial traces fail the final
check. Keep the unmodified native stream, predictor file, digests and
restart alongside the sidecar until review completes.
