# Signed vertical dust flux in two lanes

Register these six short M6b controls before execution. The
[uniform-loading runs](../RESULTS.md) left the sign and amplitude of the
inferred coefficient poorly conditioned. The [signed synthetic check](../test_flux.py)
uses manufactured moments. Here the [production two-fluid update](../../../../crates/galaxy-sim/src/dust.rs)
advects a nonuniform concentration and exchanges momentum and heat with
the gas. The [driver](../../../../crates/galaxy-sim/examples/disc-lanes.rs)
uses the [original observer](../../../../crates/galaxy-sim/examples/disc/dust_flux.rs)
and a second accounting of the two halves of every plane. All parameters
and cuts below are project choices. Earlier failures and limits stand.

## Model and prediction

Use binary64 with Ω, initial gas density and pressure equal to one, γ = 5/3,
zero shear, zero initial gas velocity and no vertical tide, self-gravity,
cooling, magnetic field or prescribed diffusion. The length unit is
√(p/ρ)/Ω and time is in Ω⁻¹. Use the existing fixed cubic Voronoi mesh
with periodic horizontal width 24/61 in both directions and reflecting
walls at z = ±3. The code stores z + 3. Use 4×4×61 and 8×8×122 cells,
Courant 0.3, longest step parameter 0.05 and inactive fall parameter
0.05. Call DiscBox::step towards each successive output at t = 0.1 j,
j = 0,…,4. The integrator can round a step up by 10% to reach a target.

Define s = −1 for x below half the width and +1 above. Evolve one
pressureless fluid. The two streams occupy disjoint halves of the box.
Set constant stopping time τ = 0.25, ε = 10⁻⁷, b = 0.2 and W = −0.04.
The initial ratio of dust to gas is r_s = ε(1 + b z + s δ) and the
initial vertical grain speed is W + s u. All horizontal speeds vanish.

| Name | δ | u | Predicted sign of Dz at j = 0,…,4 |
| --- | ---: | ---: | --- |
| reversal | 0.0045 | 0.2 | − − + + + |
| positive | −0.0045 | 0.2 | + + + + + |
| null | 0 | 0 | zero throughout |

In the trace limit the gas stays at rest. Each lane follows
dw_s/dt = −w_s/τ with no horizontal motion. For E = exp(−t/τ) and
T = τ(1 − E), the displacement is (W + s u)T. Translation preserves
the slope and gives the interior solution

    w_s = (W + s u) E
    r_s = ε [1 + b(z − WT) + s(δ − b u T)]
    mean(w) = W E
    C = mean(ρd w) − mean(ρd) mean(w) = ε u E (δ − b u T)
    K = mean(ρg) ∂z(mean(ρd)/mean(ρg)) = ε b
    Dz = −C/K = u E (u T − δ/b).

Here means are volume averages at the same z and time. The reversal
occurs at −τ ln(0.55) ≈ 0.14946. The imposed downward drift W tests
subtraction of the volume mean. No gravity drives settling. The signed
coefficient measures resolved covariance in this transient and can be
negative. The separate prescribed Fick flux in the mass update is zero.
This cannot qualify turbulent diffusion, height balance, gas convergence
or a comparison to Riols et al. The drag includes gas recoil of order ε.
The prediction neglects it and wall transients. Restrict comparisons to
the 21 observer centres |z| ≤ 1 and retain all other bins in the archive.
The maximum ballistic displacement is below 0.06 and the initial acoustic
travel distance by 0.4 is about 0.52, well inside the buffer to the walls.

## Records and reduction

Each fresh working directory must lack `profiles/`. The solver creates it
and copies all five observer TSVs into standard output. The first line is
`LANES_V1 NAME N EXECUTABLE_SHA256`. Each `FRAME j time steps repeated max_dt`
gives cumulative accepted and retried steps and the largest accepted
interval since the previous frame. It precedes 2N lines ordered by
increasing native plane then s = −1,+1. Each `LANE plane s count V M D Vw Dw`
gives the cell count, volume, gas mass, dust mass, volume times grain
speed and vertical grain momentum summed directly from the cells.
Then comes one complete [61-bin observer TSV](../PROTOCOL.md) including
its header. The last line is `COMPLETE 4`.

Require fixed cubic cell inventory, finite velocities, positive finite gas
density, gas pressure and dust mass at each frame. Reject broken cadence,
receipts, nonfinite moments, absent or duplicated rows and mismatched seeds.
Each lane covers half a native plane. Sum its two halves and group N/61
native planes per observer bin, independently of the observer's overlap
code. Require the initial lane moments and every reconstructed bin to
agree within 10⁻¹⁰ in units of its nominal volume times (1,1,ε,1,ε)
respectively. Require volume, gas and dust totals to stay within fractional
10⁻¹⁰ of the prescribed initial totals at every epoch.

Use the parent [reader](../reduce_flux.py) for the signed covariance and
centred gradient. For each interior bin compare its measured volume
mean velocity, signed Dz and K with the trace solution above. Preserve
undefined coefficients as null and fail any unsupported required bin.
No floor, sample exclusion, one-sided derivative or clipping is allowed.

| Maximum over all 105 selected bin–times | N = 61 | N = 122 |
| --- | ---: | ---: |
| Absolute Dz error, reversal and positive | 10⁻⁴ | 5×10⁻⁵ |
| Absolute Dz, null | < 10⁻⁷ | < 10⁻⁷ |
| Relative K error | 0.005 | 0.0025 |
| Absolute volume mean speed error | 5×10⁻⁴ | 2.5×10⁻⁴ |

Require the predicted sign in **every** non-null case bin and time.
For each signed case the unweighted RMS Dz error over the 84 selected
post-initial samples must decrease strictly from 61 to 122 planes.
Report each test and retain failed cases. A finite null value of Dz
is tested against zero without a sign condition.

Compute the signed flux C within each bin first. For space and time
pooling use weight V times (½,1,1,1,½) at the five epochs, normalized
by the sum of those weights over selected bins and epochs. Apply these
same weights to the analytic values. Report the pooled C, K, mean
speed, mean of the individual Dz and −pooled C / pooled K separately.
Pooling the primitive velocities or densities across time before
forming the covariance would include changes in the bulk flow.
No angular momentum stress or turbulent α is inferred here.

## Execution

Build the locked Linux release example and its test harness from the
same source with LTO off and 16 codegen units, after scoped formatting
and strict Clippy. Use fresh REANA workflows with one CPU and thread,
RAYON_NUM_THREADS=1, no nested thread teams and verified input digests.

```sh
cargo build --offline --locked --release -p galaxy-sim --example disc-lanes
cargo test --offline --locked --release -p galaxy-sim --example disc-lanes --no-run
```

Run each of the three `tests::` controls in the driver and the five
included `dust_flux::tests::` controls as `./solver NAME --exact --nocapture`
with 2 GiB. Run each of the four Python controls separately with 1 GiB
as `python3 -B -m unittest test_lanes.Lanes.NAME`. Copy check_lanes.py,
test_lanes.py and the unchanged parent reduce_flux.py into one directory.
After preflight succeeds run all six cases concurrently as
`timeout 900 ./solver NAME N` with 4 GiB each. Preserve all logs and
the provenance including compiler revision, release configuration,
executable hashes, commands and exit codes. From this directory replay
`logs/NAME-N.txt` and `logs/provenance.json` using

```sh
python3 -B check_lanes.py logs > results.json
```

A failed numerical gate returns status 1 with the complete reduction.
Malformed packets and invalid receipts are errors.
