# Explicit transport on the shearing sheet

All six [registered controls](PROTOCOL.md) passed on REANA on 26 December
2026 UTC. Each ran one exact Rust test. The [receipts](rows/provenance.json)
identify the two executables, source, resource settings and checksums of
the original output. Both release builds used Rust 1.101.0, LTO disabled
and 16 codegen units on Linux. Each workflow used one thread and 2 GiB.

## Smooth gradients

The [manufactured Fourier modes](rows/fourier_symbols_and_heat_recovery.txt)
give the following maximum absolute rate errors, normalized by the
continuum peak amplitude. Both operators involving two centred first
derivatives have the same error on this wave.

| N | Magnetic diffusion | Viscosity | Heat conduction |
| ---: | ---: | ---: | ---: |
| 8 | 0.175011 | 0.175011 | 0.046525 |
| 16 | 0.049391 | 0.049391 | 0.012540 |
| 32 | 0.012724 | 0.012724 | 0.003193 |

The finest errors are below 0.02 and each order exceeds 1.7. The
[sliding lattice](rows/sliding_cell_heating_and_pair_balance.txt)
passed the local heating and pair balance checks at all three phases.

## Energy and restart

- The [laminar shear](rows/laminar_viscous_heating_matches_seam_work.txt)
  deposited 0.016875 units of heat. The radial boundaries supplied
  the same energy. This is the consequence of using the full shear
  velocity in the strain.
- In the [circular modes](rows/circular_modes_thermalize_without_external_work.txt)
  the kinetic or magnetic energy lost was 0.001789352627. For either
  mode the difference from the integrated heat was below 7.1 × 10⁻¹³.
- For the [oblique wave](rows/diffusion_restart_boost_and_rollback.txt),
  Ohmic heat was 4.941 × 10⁻⁶, viscous heat 0.001161 and cooling 0.004671.
  The centred divergence diagnostic was 1.39 × 10⁻¹⁷ and the independent
  arithmetic-face value was 0.002430. The boost comparison, byte-exact
  restart and rollback checks passed. The [zero coefficient path](rows/ideal_defaults_and_invalid_coefficients.txt)
  produced identical version 4 checkpoint bytes through both constructors
  in this build. Restarts still require the same build fingerprint.

These results cover constant transport coefficients on a single layer
of unit depth. The comparison with published Reynolds-number sequences,
saturation statistics and the effect of the discrete Nyquist null space
in a turbulent flow remain open.
