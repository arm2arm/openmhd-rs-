# Entropy accounting on a shared gravity clock

Registered 27 December 2026 UTC for C2. Can two passive entropy
estimates follow the actual moving-face mass fluxes without changing
the gas or particle trajectory? Measure the local entropy residual
and its sensitivity to the choice of transported value. Keep all
previous force, heating and convergence verdicts.

## Three four-step controls

Use the [irregular periodic fixture](../../../../../../crates/mhd-vector-pot/examples/adaptive_mesh/fixture.rs)
with `setup(4, "equal", [0.; 3])` and **skip all mesh edits**. The
older `equal 8 volume` command edits the inventory. Here the 64 cells
move with one predictive Lloyd iteration capped at 0.1 times the sound
speed. Use binary64 ideal MHD in a unit cube, γ = 5/3, initial pressure
one, guide field (1/8, −1/16, 1/4) and the fixture's perturbations.
Keep a = 1 and G = 1 in code units. Use [the same 64 live particles](../../../GRAVITY.md)
of mass 1/16, initially at rest. Every interval lasts Δt = 2⁻²⁰.
Stop at 4Δt. Apply neither thermal compensation nor expansion.

For `8` and `4`, use the existing [volume-integrated CIC](../../PLAN.md)
gas assignment, particle CIC and common spectral field with 8³ and
4³ PM nodes respectively. For `off`, replace both fields by zero,
retaining the kicks and particle drift. This compares two force grids
on the same gas resolution. It cannot establish spatial convergence.

## Within-build identity

Run two trajectories from the same initial state. The reference calls
`joint::advance_using` with the accepted transfer book. The
[observer](../../../../../../crates/cosmology/examples/adaptive_gravity/entropy.rs)
maintains its own gas and particles, computing both fields anew.
Apply half kicks to both species, drift the particles once using the
half-kicked momentum, and use `step_with_face_entropy` on the gas
with the same motion and 100,000-image budget. Rebuild the force from
the endpoint gas and drifted particles before the closing half kicks.

Require one synchronized Heun step per interval with no retries, mixed
faces, edits or changes of support. Require every image key once and
exact equality of all five conservative posts. After **each** closing
kick compare the full native periodic gas checkpoint bytes, including
the particle count, ordered IDs, masses, positions and momenta as
binary metadata. Require byte identity before recording the SHA-256
pair. This comparison excludes the adaptive scheduler's wrapper.
Discard no failures. A missing completion record invalidates a run.

The stdout records below use whitespace-separated round-trip numbers.
Steps are one-based. Gas IDs are counters 0–63 in namespace 40. The
image offsets locate the high owner relative to the low one. Positive
face transport leaves the low owner, while positive cell transport is
inflow. The two outer entropies bracket the kicks and the middle three
sample the gas step. See [the replay rules](REPLAY.md) for formulas,
independent limits and interpretation.

```text
FACE_ENTROPY_V1 CASE DT 4 64 64
STEP k t0 t1 64 nfaces reference_sha256 observer_sha256
CELL id m0 m1 v0 v1 s_before s0 sp s1 s_after up mean rhop
FACE lo hi ix iy iz post_mass rate0 ratep dV dS up mean
END 4
```

## Execution

Build once with `cargo build --locked --release -p cosmology --example adaptive-gravity`.
Use independent REANA workflows. Preflight every exact test below and
the Python controls in [REPLAY.md](REPLAY.md) before the three runs.
Use the same locked source and release profile for all Rust targets.
For each named test use the corresponding command from the repository
root, or stage the built harness and pass the same test arguments.

```sh
cargo test --locked --release -p mhd-vector-pot --test m2c_coupled -- "ledger::$name" --exact --nocapture
cargo test --locked --release -p cosmology --example adaptive-gravity -- "entropy::tests::$name" --exact --nocapture
```

Require one passing test in each control. The seven ledger names are

- `recorded_mass_rates_use_stage_areas_and_the_moving_face_frame`
- `physical_flux_and_independent_gcl_reconstruct_all_eight_corrected_exchanges`
- `two_active_steps_reproduce_cell_gas_and_induction_budgets`
- `finer_bins_split_at_step_boundaries_and_keep_periodic_images_separate`
- `invalid_bins_and_mixed_trajectories_are_rejected`
- `entropy_follows_mass_on_deforming_uniform_gas`
- `entropy_transports_replay_both_mass_flux_stages`

The three example names are `registered_cases_only`,
`particle_witness_is_bit_sensitive` and
`only_single_matching_posts_are_accepted`.

Stage the release binary as `solver`. Use one CPU, one Rayon worker,
one thread per BLAS library, 4 GiB and 900 seconds for each case.
Preserve stdout, exit status, revision and input and output hashes.

```sh
timeout 900 ./solver entropy off 1
timeout 900 ./solver entropy 4 1
timeout 900 ./solver entropy 8 1
```
