# Gas above a rotating stellar disc

Registered 26 December 2026 before running the pair. Use the same nonmagnetic
[barred galaxy](../bar/PROTOCOL.md), level 1, start 2, with no central black
hole. This idealised Milky Way scale disc has a 3 kpc stellar scale length,
5 × 10¹⁰ solar masses of disc stars, 5 × 10⁹ solar masses of disc gas,
a 4 × 10⁹ solar mass bulge and a live Hernquist halo with mass parameter
5 × 10¹¹ solar masses. The initial truncation radius of the halo is 200 kpc.
Use 80,000 disc stars, 25,000 bulge particles, 150,000 dark matter particles,
20,000 gas sites in the disc and the usual dilute surrounding gas. The
500 kpc box uses reflecting gas boundaries and isolated gravity. The
softening is 0.15 kpc. Gas follows the same adaptive 3D moving Voronoi
method and finite two-phase source in both runs. The integration uses f64.

## Matched experiment

Use the [driver](../../../crates/galaxy-sim/examples/wind-disc.rs) with the
same realisation and star draw key. Run each case separately on REANA.
A frame is 5 Myr. The first target is 500 Myr. Keep intermediate endpoints
and any failed attempts. A shorter sequence is a pilot and must be labelled
with its actual end time. Use the initial frame to check matched positions,
velocities and masses. Keep the two ending frames in quantitative comparisons
at the same physical time.

```sh
cargo build --release --locked -p galaxy-sim --example wind-disc
target/release/examples/wind-disc thermal 100 thermal
target/release/examples/wind-disc kinetic 100 kinetic
```

The thermal case keeps the original G3 source. The kinetic case reserves
25% of the supernova energy with a target mass loading of 2. These are
experiment settings, with no fit to the Milky Way. Recompute the threshold
and pressure law with the remaining energy. Compare the complete model
change including its effect on star formation. This pair does not isolate
the kinetic term at fixed thermal regulation. There is no extra wind
energy, preferential vertical direction or suspension of hydrodynamics.
See [kinetic feedback](../../../docs/galaxy/KINETIC_WINDS.md).

## Measurements

Use the bulge centre of mass and bulk velocity, keeping the initial axes.
A face-on view uses x and y. A side view uses x and z. Record the expected
rate of locking gas into long-lived stars and the mass actually drawn.
Use the instantaneous cell rates for each map. Measure the bar with the
[existing convention](../bar/PROTOCOL.md#bar), reporting the maximum m = 2
amplitude over 0.5 kpc rings inside 8 kpc and its duration above 0.2.
Only a continuous 200 Myr interval at or above the threshold counts as a bar.

Estimate gas flow within cylindrical radius 15 kpc, using the two
0.5 kpc thick slabs centred at z = ±1 kpc. For a cell with centre in
a slab, the outward normal velocity is sign(z) times the vertical
velocity in the bulge frame. Sum mass times positive normal velocity
divided by the slab thickness. Sum negative velocities separately with
their sign reversed for the inward rate. Report both sides, the net rate,
and the contribution from outward speeds above 50 km/s. Use trapezoidal
time averages. These are sampled flux estimates. Cells may straddle a slab
edge, and circulation can count the same material more than once.
The launch counter measures kicked gas. Neither measure establishes escape.

Record the mass, metals net of synthesis, momentum, thermal and kinetic
energy transfers, pending credits and any refused sources. Require a finite
state and relative kinetic ledger closure within 10⁻¹⁰ at each output.
Keep any discrepancy visible. A single pair gives no estimate of realisation
scatter or resolution convergence. No scientific qualification depends on
seeing a bar, spiral arms, or enhanced outflow.

## Display data

Each little-endian `MWflow01` frame contains two u64 counts and time in
Gyr as f64. The f32 gas rows store x, y, z (kpc), the three velocity
components (km/s), mass (solar masses), volume (kpc³), instantaneous locked
star formation rate (solar masses per year) and specific thermal energy
((km/s)²). The f32 stellar rows store x, y, z, mass and birth time in Gyr
(−1 for the original stars). The rows include the old stellar disc and
new stars. Measurements use the unrounded state. Restart uses the complete
galaxy checkpoint, including per-cell credits in the kinetic case.
