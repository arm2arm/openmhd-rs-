# Mass, angular momentum and energy across fixed surfaces

Registered before running the new diagnostic for
[#15](https://github.com/arm2arm/openmhd-rs-/issues/15).
The [historical moving cloud](../../mhd-archive/README.md#unmagnetized-moving-cloud)
had only snapshots. Its inferred surface transfers missed the measured
enclosed mass changes by 0.13–0.30 cloud masses. Here each face record
comes from the two rates used to advance a magnetized flow. This is a new
test of bookkeeping on the existing short contraction, with no change to
the initial state, step, solver or previous acceptance criteria.

## Inherited pair

Use the [registered blob](../gas-blob/registration.json) and
[magnetic extension](../gas-blob/magnetic.json) with all
[22 comparisons](../gas-blob/MAGNETIC.md). The periodic unit box has a
fixed regular 8³ Voronoi mesh. The gas starts at rest with pressure 0.1 and
density 1 + 2 max(0, 1 − (r/(3/8))²)³ about (1/2,1/2,1/2), integrated by
the existing tensor two-point Gauss rule. Initial B = (0,0,1/8), periodic A
and cleaning scalar zero. Use ideal MHD, γ = 5/3, μ₀ = G = a = 1, code units
and binary64. No cooling, rotation, sinks, expansion or open boundary.

Advance 16 global steps of 1/128 with the [existing example](../../../crates/cosmology/examples/gas-blob.rs).
The periodic 8³ FFT particle-mesh force omits the zero mode and uses matched
cloud-in-cell deposition and interpolation. The gravity case takes a half
kick before the MHD step and a half kick with the updated force after it.
The control omits both. The existing diagnostic for divergence still reports
dimensional volume RMS for the trace of the linear least-squares fit to B,
the signed sum of arithmetic face values per volume and the sum using
limited reconstructed face values.

The optional [surface record](../../../crates/cosmology/examples/gas_blob/surface.rs)
emits the initial and all 16 accepted cell states with centroid, volume,
integrated mass, momentum, MHD energy, B and acceleration. Each step retains
all 1,536 canonical faces with both owner IDs, periodic image, both
area-weighted Heun rates, signed integrated exchange and the integral of
absolute net mass rate. The [ledger](../../../crates/mhd-vector-pot/src/moving3/ledger.rs)
and Euler predictor come from the same accepted step. Require fixed
areas, zero swept volume and zero geometric correction. The optional file
is created exclusively. Existing invocations keep their output format.

## Independent measurements

The [reader](check_surface.py) enumerates the periodic faces from integer
coordinates, including 192 seam faces per step. Check all owners, images,
clocks, finite values, positive mass and internal energy, initial guide
field and zero velocity. Require identical initial gas and B in the two
cases. Each control acceleration must be zero. Match the initial and final
core masses and final field perturbation RMS to the corresponding standard
output within 10⁻¹² relative for serialization and summation order.

Use two static unions of whole cells. Both are away from the periodic seam.
Indices start at zero and the upper bound is excluded.

| Volume | Cell selection | Cells | Boundary faces |
| --- | --- | ---: | ---: |
| Core | Registered centroid radius < 3/16, equivalent to [3,5)³ | 8 | 24 |
| Offset | [4,6) × [3,6) × [4,6) | 12 | 32 |

The offset volume reduces symmetry cancellation in the torque measurement.
The origin for all moments is the fixed box centre.

### Signed and gross transfers

For old and predictor rates *a* and *b*, the signed transfer *F* is
Δt (*a* + *b*) / 2. Require equality with the accepted exchange in all
five conserved components. Apply −*F* to the lower ID and +*F* to the
higher ID. Interior faces cancel in subvolume mass, linear momentum and
energy. For each boundary face accumulate the signed contribution to the
interior cells, so positive means a gain.

Integrate the positive and negative parts of the linearly interpolated
**net numerical mass rate** separately. If the signs differ, the two
triangles have areas Δt max(*a*,*b*)²/(2|*b*−*a*|) and
Δt min(*a*,*b*)²/(2|*b*−*a*|). Otherwise use the sign of the single
trapezoid. Check the sum against the production absolute exposure within
10⁻¹² relative. Report inward and outward mass separately by face-normal
axis x, y and z. The z faces are normal to the initial guide field. This
cannot distinguish coexisting counterflows on a face or determine whether
gas escapes from the cloud.

### Forces, energy and moments

For half-step duration *h*, use the opening mass and acceleration for
impulse **I₀** = *h m₀* **g₀**, and the closing values for **I₁**. Recompute
work independently of the gas energy change, using the momenta before
the first and after the second kick.

```text
W = I₀ · (p₀ + I₀/2) / m₀ + I₁ · (p₁ − I₁/2) / m₁
ΔU = sum(signed face gains) + (0, I₀ + I₁, W)
```

Check this identity in every cell and in both regions. MHD energy comprises
thermal, kinetic and magnetic energy. The source accounts for gravitational
work. No invariant of gas plus gravitational potential energy is assumed.
Report each region's magnetic energy Σ V |B|²/2 and largest cell |B| at
both endpoints, plus their ratios to the initial values.

Define discrete angular momentum **L** = Σ **rᵢ** × **pᵢ**. Use **r_f** at
the midpoint of adjacent centroids for the face position and **Jᵢf** for
the signed momentum gain of an inside owner on that face. Close

```text
ΔL = Σ_boundary r_f × Jᵢf
   + Σ_inside i Σ_incident f (rᵢ − r_f) × Jᵢf
   + Σ_inside i rᵢ × (I₀ᵢ + I₁ᵢ) .
```

The second term retains the effect of storing momentum at cell centroids,
including the contributions from internal faces. All three terms are
computed independently of ΔL and reported separately. A small balance
error does not imply a small discrete torque or conservation of angular
momentum by the spatial method.

### Limits

Retain the [original global checks](../gas-blob/check.py) unchanged.
For this diagnostic reuse the registered 10⁻¹⁰ normalized budget tolerance
for the following closure checks.

- Each step and cell, maximum absolute component residual of ΔU.
- Each step and cumulatively in both regions, the same residual, plus
  |ΔM − inward + outward| and the Euclidean norm of the angular residual.

Use initial mass M, M times the background sound speed √(γ × 0.1) for
momentum and initial MHD energy E, each for the cell or region in question.
Normalize angular momentum by M times the same speed times the unit box
length. This scale stays positive for zero initial spin. Gross transfers,
torque magnitudes and local magnetic amplification have no new physical
thresholds. A successful replay covers the two specified fixed volumes only.
It cannot establish a rotating-cloud solution, magnetic braking, a jet,
an outflow boundary or convergence.

## Execution

Record source revision, compiler profile, binary digests, workflow IDs and
payload hashes. On the Linux build host run

```sh
cargo fmt -p cosmology --check
cargo clippy --offline --locked -p cosmology --example gas-blob -- -D warnings
export CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16
cargo build --offline --locked --release -p cosmology --example gas-blob
cargo test --offline --locked --release -p cosmology --example gas-blob --no-run
```

On REANA verify the binary digests and run the two preflights independently,
one CPU and 2 GiB each. The Rust test checks equality of the observed and
ordinary accepted magnetic step following a real gravity impulse.

```sh
"$TEST_BIN" --exact surface::tests::ledger_preserves_the_kicked_magnetic_step
python3 -m unittest discover -s benchmarks/gravity/blob-surface -p 'test_*.py' -v
```

After both pass, run these two cases in separate simultaneous REANA
workflows using one CPU, 2 GiB, and one thread each for Rayon, OpenMP,
OpenBLAS and MKL. The driver is the same locked release binary.

```sh
"$DRIVER" magnetic-gravity --surface gravity.faces > gravity.txt
"$DRIVER" magnetic-control --surface control.faces > control.txt
```

Preserve both stdout files and both sidecars. The surface reader accepts
gzip-compressed sidecars with a `.gz` suffix. Both reductions are required,
using Python 3.9 or later and the standard library, one CPU and 1 GiB.

```sh
python3 benchmarks/gravity/gas-blob/check.py --magnetic gravity.txt control.txt > baseline.json
python3 benchmarks/gravity/blob-surface/check_surface.py gravity.faces control.faces gravity.txt control.txt > balances.json
```
