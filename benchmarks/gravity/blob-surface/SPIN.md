# Signed angular momentum in a weakly rotating magnetic cloud

This [#15](https://github.com/arm2arm/openmhd-rs-/issues/15) control
adds nonzero initial angular momentum to the [stationary magnetic
pair](PROTOCOL.md). Use exactly the same setup, thermodynamics, fixed
periodic grid, two regions, kicks, Heun update, solver and audit.
The sole physical change is a compact velocity at each cell centroid.
For displacement r = (x,y,z) from the box centre and sign s = ±1 set

    v = 0.5 s max(0, 1 − |r|² / (3/8)²)² (−y, x, 0).

Use the cell-averaged density and total energy including this velocity's
kinetic energy, pressure 0.1 and uniform vertical B = 1/8. This
independently specified experiment is not a rotating equilibrium.
The two senses have equal energy, zero bulk momentum and opposite
initial angular momentum. Use both signs with and without gravity.
Advance 16 steps of 1/128. Do not extend the endpoint.

## Measurements registered before the simulations

Require the static-cell and fixed-surface balances of the [original
ledger](PROTOCOL.md) at every step and cumulatively, including
the internal lever-arm term. Check opening density quadrature, field,
momentum and energy in all 512 cells to 10⁻¹⁴ absolute. Require an
identical fluid seed between each gravity/control pair. Check positive
density and pressure, the original global normalized mass, momentum,
energy minus kick work, kick residual and mean-field drift below 10⁻¹⁰.
Keep finite dimensional volume RMS values for all three divergence
estimators. Retain the initial core angular sign.

For the centred core compare ratios of mass, signed axial angular
momentum, specific axial angular momentum and magnetic energy. Also
compare gross mass in and out and outward mass on the two z sides.
Under spin reversal require each of these seven scalar differences
below 10⁻¹⁰ absolute. This uses the symmetry of the centred region.
Do not require the asymmetric offset region to be invariant. Report
field amplification, directional surface transport and torque without
a threshold. A gain in a fixed region is not the amplification of a
particular parcel. No unbound flow can be identified in this box.

## Execution

Verify the earlier two ledgers and their signed comparison first.
After formatting and strict Clippy, build the locked Linux gas-blob
example and its test harness from one revision in release mode with
LTO off and 16 codegen units. Use one CPU, one Rayon thread and
2 GiB per Rust job with BLAS and OpenMP single-threaded. On REANA run
each of these exact tests independently with `--exact --nocapture`.

* `tests::spin_pair_preserves_blob_density_pressure_and_guide`
* `tests::spin_pair_reverses_angular_momentum_without_bulk_motion`
* `surface::tests::spin_headers_keep_legacy_baseline`
* `surface::tests::ledger_preserves_the_kicked_magnetic_step`
* `tests::fixed_mhd_impulse_preserves_field_pressure_and_restart`

Also require all original [surface reader controls](test_surface.py)
and all [three signed spin controls](test_spin.py) on REANA, one
workflow each with 1 CPU and 1 GiB. If these pass, run four concurrent
workflows, one per NAME (plus-gravity, minus-gravity, plus-control,
minus-control). Execute `./solver spin-NAME --surface record.faces`.
Retain stdout as `spin/NAME.txt` and the gzip-compressed sidecar as
`spin/NAME.faces.gz`. Verify executable and stream digests. The header
is `BLOB_SPIN_V1 NAME 8 16 DT`. The remaining records follow the same
surface schema as before. Run `python3 -B spin.py spin` in this directory.
