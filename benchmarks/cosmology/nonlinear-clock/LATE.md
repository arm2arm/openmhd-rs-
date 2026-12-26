# Short gravity restart from the last matched epoch

Registered 26 December 2026 UTC for [#66](https://github.com/arm2arm/openmhd-rs-/issues/66).
Use the binary64 64³ `rust512-half` snapshot at a = 1 from the
[matched campaign](HISTORY.md), 60,198,332 bytes after decompression,
SHA-256 `01031636248e545b2330f3f7577eba82bfafeb94d5177d6a84e64066587cad5c`.
Advance to a = 1.0048. This short continuation past redshift zero uses
the latest retained halo population without interpolation. All rows
inherit its earlier errors. There is no matched GADGET-4 reference here.

Use the [original clock plan](../gravity_time_bins_validation.json)
for background, units, softening, mesh, assignment and maximum bin.
The periodic cube spans 100 comoving Mpc/h, with 512³ TSC force mesh,
ε = 0.01 comoving Mpc/h, flat ΛCDM, Ωm = 0.308, H₀ = 100 and
G = 43.0187083681447. Use km/s for peculiar velocities and 10¹⁰ solar
masses/h for masses. No gas. Clip the last step to the target.

| Case | Force | Maximum Δ ln a | PM intervals | η |
| --- | --- | ---: | ---: | ---: |
| reference | direct split | 0.0003125 | 16 | shared |
| refined | direct split | 0.00015625 | 31 | shared |
| coarse | direct split | 0.0025 | 2 | shared |
| bucket | direct split | 0.0025 | 2 | 0.0025 |
| local | direct split | 0.0025 | 2 | 0.000625 |
| meshclock | direct split | 0.00125 | 4 | 0.0025 |
| opened | TreePM θ = 0 | 0.0025 | 2 | 0.0025 |
| tight | TreePM θ = 0.15 | 0.0025 | 2 | 0.0025 |
| quad | TreePM θ = 0.30 | 0.0025 | 2 | 0.0025 |

Use a locked Linux release, LTO off and 16 codegen units. Require
formatting, strict Clippy and the periodic-box mixed-clock, restart,
uniform-force, linear-growth and both cosmology-box input controls
on the same source. Verify the input and binary hashes. Run controls
and trajectories on REANA, one workflow per case. Each trajectory
uses eight Rayon threads, eight CPUs, 20 GiB, single-threaded BLAS
and OpenMP and at most one hour. Retain all failures.

Apply the [earlier metrics](PROTOCOL.md) against the 16-step
reference. Report sensitivity to the 31-step reference separately.
Require normalized momentum drift below 10⁻¹⁰, unchanged IDs and
masses, the exact initial snapshot, finite values and the specified
clock. Require mixed bins on every adaptive interval. All six
adaptive trajectories must have periodic position RMS ≤ 0.00207873 ε
and relative peculiar velocity RMS ≤ 0.0005504. Preserve the earlier
[opened tree](TREE.md) identity checks against direct buckets, including
bin populations, pair counts, position within 10⁻¹⁰ box lengths and
relative velocity below 10⁻¹⁰. The shared coarse case is diagnostic.

Report four direct power bands, coherence and friends-of-friends
membership against the 16-step reference under the [original estimator](STRUCTURE.md).
Keep the original time tolerances. Report pairs lost and gained
without a new threshold. Stop on invalid inputs or missing particle
identities. Failure blocks escalation. No full-history acceptance or
production clock selection follows from these short controls.
