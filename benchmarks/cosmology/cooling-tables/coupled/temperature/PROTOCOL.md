# Direct temperature reader for #546 and #547

Registered 30 December 2026 UTC against the unmodified solver tree
`798447dc40f4033c042206c1ff606581ae4f1fc2`. Overlay one Rust example
inside the REANA worker. Build it once for Linux x86-64 after formatting
and strict example Clippy. Use the locked dependencies, release LTO
off, 16 codegen units, four CPUs and 16 GiB. Keep build intermediates
in worker scratch. Compress the executable and check its round trip
there. Require verified build and checksums before releasing any cases.

Each pair of little-endian binary64 values is proper gas mass density
in kg/m³ and specific thermal energy in J/kg. Evaluate direct primordial
H/He ionization equilibrium with the cold and hot extensions enabled,
the chosen common scale factor a and either zero radiation or the public
synthetic history at 0.05 dex. The output is a little-endian binary64
temperature in K per cell in the same order. No source stepping, table
interpolation in T or additional heating. Never stage a private UV file.

Use one REANA workflow per case and submit all independent jobs
concurrently with one CPU, one thread and 2 GiB each. Validate the
executable, input, output and radiation metadata. For positive cases
compute u from the specified T independently in Python Decimal using
the [project equations](../../../../../docs/galaxy/COOLING_RATES_SPEC.md),
direct H/He population weights and charge bisection. Require agreement
of u at 80 and 100 decimal digits within 10⁻²⁰ relative before passing
the binary64 input to Rust. Every returned temperature must agree to
10⁻¹⁰ relative. The synthetic UV interpolation test at z = 4 must also
change the expected energy by at least 1% relative to zero UV.

| Case | History | a | ρ (kg/m³) | T (K) |
| --- | --- | ---: | ---: | ---: |
| cold | zero | 0.2 | 10⁻²⁵ | 100 |
| atomic | zero | 0.2 | 10⁻²⁵ | 14,000 |
| hot | zero | 0.5 | 2.45 × 10⁻²⁵ | 10⁹ |
| onset | synthetic | 0.1 | 10⁻²⁵ | 14,000 |
| lit | synthetic | 0.2 | 10⁻²⁵ | 14,000 |
| later | synthetic | 0.5 | 2.45 × 10⁻²⁵ | 45,000 |

For `stream` at synthetic a = 0.2, repeat the ordered sequence
(10⁻²⁵, 14,000), (10⁻²², 14,000), (10⁻²⁵, 50,000) 513 times.
Require all 1,539 temperatures and binary lengths to match. For
`empty` require success with zero output and a zero count. For
`tail` append a truncated pair after a valid record. For `density`,
`nonfinite` and `outside` supply zero density, NaN energy and
positive energy below the cold extension respectively. For `epoch`
and `profile` use a = 0 and an unknown history. Require nonzero exit
and no success receipt for every refused stream. Always discard stdout
of a failed call, which may contain a valid prefix.

This is a diagnostic of a one-temperature, primordial gas consistent
with the selected radiation history. A two-phase caller must supply
the mass density and specific energy of the thermally active phase.
No cosmological simulation, catalogue reduction or physical
applicability test is released by this protocol.

### Reader assertion correction, 30 December 2026 UTC

The first `epoch` control expected the Rust variant `InvalidQuery` at
a = 0. Its job failed the extra message check. The pinned
`valid_epoch` uses `OutOfRange` for a finite nonpositive value and
`InvalidQuery` only for nonfinite a. Correct only the expected variant
and rerun that case on the same binary. Retain the failed workflow.
The input, required nonzero exit, absence of a success receipt and
all temperature limits are unchanged.
