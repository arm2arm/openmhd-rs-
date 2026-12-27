# Closing impulse from the measured work of a reflected pair

Registered 26 December 2026 UTC before execution. The
[first-step bounds](../RESULTS.md#can-sharing-work-alone-prevent-the-first-loss)
exclude changing the work allocation alone at 8³. This short diagnostic
changes the momentum of each pair of reflected gas cells at fixed
measured work. It tests whether the remaining entropy loss arises in
the fluid update. An impulse between distant symmetry partners has no
general local interpretation in 3D. A small energy residual cannot
qualify the force, establish spatial convergence or resolve a shock.

## Method

Use the [original crossing](../CROSSING.md) in a periodic unit cube with
G = H₀ = 1, Einstein–de Sitter expansion, 16% gas, γ = 5/3, binary64,
zero magnetic field and fixed comoving gas sites. Keep the integrated
[layer force](../slurm/INFALL.md), ε = 1/16, opening kick, hydro
corrector and particle kicks. At each shared face transport the
accepted signed mass using the original two endpoint potentials and
the existing layer work split. Keep the equal and opposite conservative
hydro contributions and the full energy increments.

For each cell let w be the face work less the actual opening kick
energy. Let m and q be mass and specific canonical momentum after
hydro, and I the unmodified closing impulse along x. Set

    heat = w − I (q + I/(2m)).

For cells L and R related by x → 1−x at the same transverse index,
let d be the difference of the provisional closing velocities
q + I/m, and μ the reduced mass. The pair receives an additional
(+J, −J) chosen by

    d J + J²/(2μ) = heat_L + heat_R.

Choose the root nearest zero using the rationalized quadratic formula.
A negative discriminant or ambiguous sign rejects the step. Reject loss
of transverse or reflection symmetry, nonpositive pressure, lost
force identities and unacceptable CFL as in the original measurement.
Use no floor, heat redistribution or fallback. Recompute the primitive
state and rates through the existing fixed-grid kick. The next opening
kick uses the actual endpoint layer force. Seal this option as
`c2-layer-paired-impulse-v1` in the native restart.

For every interval sum the absolute values over cells of the heat
before and after correction, the nominal closing impulse, and its
change. Sum the absolute net change of impulse over reflected pairs.
The two heat columns compare the two candidate closing kicks on the
*same hydro update*. Only the first interval shares its starting state
with the archived unmodified run.

## Controls

Run both release tests individually on REANA. The first checks the
quadratic with unequal masses, small changes of either sign and
infeasible inputs. The second compares an 8³ Drift step with its
unchanged control, rejects both crossed restart choices and reproduces
the second step and native checkpoint on continuation.

- `coupled::paired::tests::nearest_root_keeps_relative_direction_and_rejects_impossible_work`
- `infall::tests::paired_impulse_preserves_transport_and_seals_the_restart`

Use `cargo test --locked --release -p cosmology --example sheet-force -- NAME --exact --nocapture`.
Build the same executable with `cargo build --locked --release -p cosmology --example sheet-force`.
Use a separate workflow and output directory for each case, one
four-thread Rayon pool with four CPU cores and 10 GiB per case. Record
revision, compiler, flags, executable hash, command, status, complete
CSV and stderr. Keep rejected cases. Preserve the earlier failures.

The first-update comparison uses 8³, 16³ and 32³ cells per component,
192 and 384 step clocks over a = 0.25 to 0.625, and both Drift and
limited linear. Stop at step one on the unmodified clock. For example,

```sh
sheet-force --infall --threads 4 --paired-impulse 8 192 0.0625 --stop-at-step 1
sheet-force --infall --threads 4 --limited-linear --paired-impulse 8 192 0.0625 --stop-at-step 1
```

Check the first updated density, particle trajectories, transferred mass,
gas and face work, and gas and binding energies against the archived
step to 1e−10 in code units. Demand positive pressure and density,
0 < CFL ≤ 1 and finite rows. Retain the original force, momentum,
mass, potential, mass-transfer and kick bounds of 1e−10, and the 1e−11
limits on face-work and energy accounting discrepancies. Require
nonzero original heat and impulse changes, corrected heat and net
impulse changes below 1e−14. Independently reconstruct the velocity
change and kinetic-to-thermal conversion from the two final states.

Report the minimum plane K/K₀, mean central K/K₀, minimum pressure
and total thermal energy divided by its adiabatic lower bound. Keep
any decrease of local K/K₀ or of the thermal ratio below 1 by more
than 1e−10 as a separate physical failure. Stop before longer histories
if the short controls fail. First-update results cannot assess heating
up to the fold, central heating at the original endpoint, particle
reversal, or any of the later [spatial tests](../slurm/SPATIAL.md).

## Replay the first interval

Save output as `drift-8-192.csv` etc., naming the limited-linear runs
`linear-8-192.csv`. Run `python3 -B check.py DIRECTORY` from this folder,
or append `--case drift-8-192` for one run only. The standard-library
reader verifies the three original archive hashes and uses the matching
reference trajectory. The changes of plane velocities independently give
the additional impulse and the difference of kinetic energy between the
two runs. Verify cancellation of paired momentum changes, agreement of
the summed absolute impulse and heat changes with the driver's values,
and compensation of each plane's kinetic change by its thermal change to
1e−14 in code units. An exception indicates a failed control. A complete
JSON report with exit status one preserves a physical failure even if
the accounting checks passed. The report's `physical_pass` applies only
to the entropy and thermal bounds for this first interval.
