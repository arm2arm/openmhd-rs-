# A central black hole in the expanding gas box

The [G3 box](COSMIC_STARS.md) can evolve one gas-funded black hole
with thermal feedback in a serial or distributed run. It is off by default.
The small box uses the accretion model in [Khalatyan et al. 2008,
§2.3, pp. 6–9](https://arxiv.org/pdf/0712.3289#page=6) (K08). For isolated
galaxies see [the separate model](BLACK_HOLES.md).

## Distributed control

An initial [rank-owned G3 box](COSMIC_STARS.md#rank-owned-thermal-source)
can call `Universe::enable_divided_k08(config)` collectively before its first
step. The original `enable_k08` remains single-process. The [site query](../../benchmarks/cosmology/seed-mpi/README.md)
uses distributed mesh and tree potentials. The [gas source](../../benchmarks/cosmology/k08/mpi/README.md)
selects the nearest 40 cells with the 41st distance defining the kernel
radius. Rank zero contributes the sink once to gravity and the global
sums. All ranks hold the same orbit and closing acceleration.
With the [joint particle clock](../../benchmarks/cosmology/particle-blocks/README.md)
the one sink can take substeps with dark matter and existing stars.
Pair scheduling starts on the interval after seeding. The rate limit,
gas transfer and thermal energy deposition stay at outer boundaries.
With [distributed stellar winds](COSMIC_MPI.md#paired-stellar-winds),
the gas supplied to the sink already includes the accepted paired
impulses. The sink's thermal feedback is accounted for separately.

[The small seed control](../../benchmarks/cosmology/live-k08-mpi/README.md)
exercises assembly and drift. [A larger aperture](../../benchmarks/cosmology/active-k08-clocks/README.md)
also exercises accretion and heat with dark substeps. Both use a
manufactured lattice. The [4 → 3 → 2 rank experiment](../../benchmarks/cosmology/source-restart/README.md)
restored the orbit and feedback budgets through two MPI restarts. These
controls address one designated aperture. A population of holes and
mergers in an expanding box remains open.

The current opt-in K08 source sums nonnegative stellar masses in exact
binary limbs and rounds once on both layouts. The earlier serial left
fold could round below the activation boundary for the same stars.
[Boundary and failed-transfer checks](../../benchmarks/cosmology/active-k08-clocks/SOURCE_CHECKS.md)
document this numerical change. Older runs remain tied to their sources.

## Run a short control

These single-process examples use separate REANA workflows. Use a fresh output
directory for each. The 4³ dense fixture and very large stellar aperture
exercise the code in a few steps. They describe no physical galaxy.

```sh
cargo run --release --locked -p galaxy-sim --example cosmic-box -- \
  stars-zero-uv --dense 4 0.0101 1 control 0.678 1e-12 17
cargo run --release --locked -p galaxy-sim --example cosmic-box -- \
  stars-zero-uv --dense 4 0.0101 1 central 0.678 1e-12 17 \
  --k08-bh 0.0101 0 245
```

Resume both commands with an end scale factor of 0.010101 to include the
first possible active interval. Stopping at the seed epoch in both cases
matches the first time step. Later time steps can differ because of the
gravity, gas and accretion limits. Compare at common scale factors. Keep
initial conditions, stellar random key, mass target and any paired
`--wind-fraction F --wind-loading ETA` settings identical. The control
omits the hole entirely. In the BH run the high-temperature cooling range
extends from 10⁸ to 10¹⁰ K for AGN-heated gas. The rates below 10⁸ K agree.

The three required `--k08-bh` values are

1. **Seed scale factor.** Choose a value after the initial state and at
   most 1. The gravity step is clipped to this endpoint. For a target near
   K08's reported seed completion at z ≈ 5.4, a = 0.15625. Assembly may
   take more than one step.
2. **Dark index.** Supply the zero-based index of a dark tracer of the
   desired progenitor in the initial `Universe.dark` catalogue. For
   `START.csv GROUP` this is the *grouped, spatially sorted* order in
   [the driver](../../crates/galaxy-sim/examples/cosmic-box.rs). CSV IDs
   cannot be substituted. Source runs keep that order fixed.
3. **Radius in physical kpc/h.** At the seed epoch this selects the search
   sphere around the tracer. Thereafter the same physical aperture, centred
   on the moving hole, measures stellar mass. It may span at most half the
   box width at seeding. Both searches use nearest periodic images.

The library calls are `Universe::enable_stars(config)` followed by
`enable_k08(K08Config { seed_a, anchor, radius_kpc_h })` before stepping.
Use `k08()` for the model, diagnostics and budgets. `black_hole()` returns
the particle once assembly has begun. These examples use an undivided
periodic box. See [MPI commands](COSMIC_MPI.md#run-and-resume-on-a-different-rank-count)
for the divided case. K08 requires at least 41 gas cells in the box. Legacy gas
and dark runs do not enable stellar or BH sources.

## Seed, freeze and activation

- At the selected endpoint the gravity solver adds the mesh and short-range
  **specific** potentials for each mass carrier, without self interaction.
  The deepest gas centroid, existing star or dark particle within the search
  sphere gives the seed position. Ties follow catalogue order. This search
  precedes births and accretion. The hole subsequently moves with ordinary
  collisionless kicks and drifts. There is no repositioning or added drag.
- [K08 p. 7](https://arxiv.org/pdf/0712.3289#page=7) prescribes rapid
  growth to 2 × 10⁷ solar masses/h without specifying its rate. At each
  assembly endpoint the implementation requests the remaining seed mass
  from gas, subject to the same half-cell cap as ordinary accretion. Gas
  supplies all mass, metals and momentum. Assembly supplies no AGN heat.
- Stop growth at that mass until the enclosed mass in actual stellar
  particles reaches 1.2 × 10¹⁰ solar masses/h. This aperture is a proxy for
  membership in the host. A satellite inside it can contribute, and an
  incorrect dark tracer can seed the wrong object. Activation latches at
  the first qualifying endpoint, including new births. Accretion starts in
  the next interval. K08's z ≈ 4.2 is an outcome of their assembly history.

## Gas coupling

The [source implementation](../../crates/galaxy-sim/src/cosmic/stars/k08.rs)
operates after G3 and optional wind kicks at the end of the accepted
hydro and gravity trial. It finds the 40 nearest distinct gas centroids,
breaking distance ties by cell index, and uses the cubic spline with
support ending just beyond the 41st distance. For spline weights wᵢ,
comoving volumes Vᵢ, gas masses mᵢ and scaled internal energies Uᵢ,

- ρ = Σ(wᵢ mᵢ) / Σ(wᵢ Vᵢ) × M / (a L)³
- cₛ² = (γ − 1) Σ(wᵢ Uᵢ) / (γ Σ(wᵢ mᵢ)) × (1000 / a)²
- Ṁ = min[4π × 300 × (G Mᵦₕ)² ρ / cₛ³, 4π G Mᵦₕ mₚ / (0.1 σₜ c)]

Here M and L are the [box unit conversions](COSMIC_STARS.md#source-and-clock)
to kg and m. Mᵦₕ in the rate is in kg, G = 6.67430 × 10⁻¹¹ SI, and the
source integrates over physical seconds. The sound speed follows the
printed P/(γρ) expression on [K08 p. 8](https://arxiv.org/pdf/0712.3289#page=8).
The rate has no relative-velocity term. These choices differ from the
isolated Bondi–Hoyle prescription. The explicit active step is limited to
5% of the Eddington e-fold time, in addition to the usual gas and gravity
limits.

The requested mass is Ṁ Δt. The mesh transfers the mean share
wᵢ mᵢ / Σ(wⱼ mⱼ) smoothly in place of the random whole-particle draws on
[K08 p. 9](https://arxiv.org/pdf/0712.3289#page=9). One common reduction
keeps every debit at or below half its cell's mass. The hole gains the
full transferred mass and momentum. Gas loses proportional cloud mass,
metal mass and energy. The hole retains the metals. Radiative efficiency
sets luminosity only. Active gas receives 0.05 × 0.1 × ΔM c² immediately
as thermal energy with the same weights, using **actual** accreted mass.
There is no direct AGN momentum kick. Entropy is reset and deferred
gravitational work stays with the gas.

The gravity catalogue ends with the hole after gas, dark matter and stars.
A change in mass triggers one joint gravity refresh with stellar births.
The gas step limit is updated after heating. A rejected trial discards all
changes, including the seed, stellar draws and wind reserves.

## Measurements and restart

`holes.tsv` has one row per accepted step. Masses are in 10¹⁰ solar
masses/h, positions in comoving Mpc/h, velocities in a times peculiar km/s
and energies in box mass × (km/s)². A zero mass marks a pending seed.
`active_since` is zero until activation. `host_stars` is the aperture
inventory. `radius_kpc_h` is the gas kernel radius, separate from the
input aperture. The SI columns give pre-transfer gas properties, both
candidate rates and realized active accretion. Unsampled quantities are
zero. For active luminosity in watts multiply `actual_kg_s` by 0.1 c²
with c in m/s. Columns ending in `_step` are individual transfers.
`seeded`, `accreted`, `heat`, `swallowed` and `scaled_exchange` are totals.

Swallowed energy is removed thermal energy plus the kinetic energy lost
when mixing the accreted streams with the hole. The change in the hole's
bulk kinetic energy already enters `Universe::energy()`. For a scaled
energy check compare the following quantity to its initial value, allowing
for the underlying integration error.

```text
thermal + kinetic + owed + released
  − scaled_thermal − scaled_binding − scaled_wind − scaled_exchange
```

`scaled_exchange` sums a² (heat − swallowed) over individual steps.
`scaled_binding` includes the joint a ΔW from stellar births and BH
transfers, already present in `released`. Take these terms from
`holes.tsv`, `sources.tsv` and, when enabled, `winds.tsv`. Include the
BH inventory in total mass, metal and momentum comparisons.

For divided sources use [the collective checkpoint API](COSMIC_MPI.md#distributed-checkpoint).
The reader checks the K08 configuration and next gravity clock with the
source key. It restores the seed state, orbit, latch and both budgets.
The [normal MPI driver](../../benchmarks/cosmology/source-driver-mpi/README.md)
resumed an active seed on three ranks after a two-rank write.

For an undivided box with a black hole enabled, `stellar_checkpoint()`
selects the SHA-256 checked `C3k08v01` schema. The checkpoint binds
the seed settings and existing stellar and wind
configuration, stores the particle, latch, sample and both budgets and
rebuilds gravity with the hole on load. Use `from_source_checkpoint` with
the original configuration or repeat the driver command with the same
directory. Disabled runs retain their old checkpoint formats.

## Scope of the evidence

See the [small-box results](../../benchmarks/cosmology/k08/README.md)
and [test criteria](../../benchmarks/cosmology/k08/PROTOCOL.md).
The standard 50 Mpc/h, 128³ gas input has a mean gas mass of about
7.97 × 10⁸ solar masses/h, roughly 40 times the seed. K08 had
1.48 × 10⁶ solar masses/h per gas particle. The box also uses one
comoving softening for all species. The code has no bound group finder,
automatic halo seeding or cosmological BH mergers.
The zero-UV gas model, existing metal range and [C1 and C2 validation
limits](../DEVELOPMENT_STATUS.md) still apply. A calibrated zoom and a
matched comparison of galaxies with and without AGN remain separate work.
