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

## Short restart results on 27 December 2026 UTC

All seven prerequisite tests passed on REANA. The six adaptive cases
kept mixed bins in every interval and passed both particle limits.
The two-step shared diagnostic exceeded both limits, even though its
largest power difference was only 2.85 × 10⁻⁷. The membership comparison
alone also missed this error. Each case kept the same 48,930 members
and 12,115,553 same-group pairs as the reference.

The table gives periodic position RMS in units of ε and relative
peculiar velocity RMS against each of the two shared references.
See the [full measurements](../../../tests/reference/c1_nonlinear_clock/late-1d7e6b3b46/results.json)
for the signed power ratios, coherences, bin populations and pair kicks.

| Case | Position, 16 steps | Velocity, 16 steps | Position, 31 steps | Velocity, 31 steps |
| --- | ---: | ---: | ---: | ---: |
| coarse | 7.2691e−3 | 4.3472e−3 | 7.3187e−3 | 4.3745e−3 |
| bucket | 1.2860e−4 | 4.1915e−5 | 1.4378e−4 | 5.3707e−5 |
| local | 1.2881e−4 | 3.9349e−5 | 1.1482e−4 | 1.0528e−5 |
| meshclock | 7.3104e−5 | 3.7468e−5 | 9.1349e−5 | 4.3889e−5 |
| opened | 1.2860e−4 | 4.1915e−5 | 1.4378e−4 | 5.3707e−5 |
| tight | 1.2860e−4 | 4.1915e−5 | 1.4378e−4 | 5.3707e−5 |
| quad | 1.2863e−4 | 4.1931e−5 | 1.4381e−4 | 5.3723e−5 |

Against direct buckets the opened tree differed by 5.09 × 10⁻¹⁴ ε
or less in position RMS and 3.67 × 10⁻¹⁵ or less in relative velocity.
The interval boundaries, populations and pair kicks matched. TreePM
caches the initial long field in its constructor, so the first interval
reports one PM evaluation for TreePM and two for direct buckets.
The [reader](late_review.py) checks these counts separately. Normalized
momentum drift was below 3.5 × 10⁻¹⁶ in all nine runs.

These results apply to the interval from a = 1 to 1.0048 only. They
cannot resolve the earlier [matched-history discrepancies](HISTORY.md)
or establish convergence over a full mixed-clock history.

## Reproduce the reduction

The [receipts](../../../tests/reference/c1_nonlinear_clock/late-1d7e6b3b46/provenance.json)
identify the release build at `1d7e6b3b46` and the input, executable,
driver and stdout digests. The registration is at `6290fe40` and
the [REANA driver](late_case.py) at `79375c6d`. The repository retains
the receipts and reduced data. Native particles need the retained
matched snapshot and the nine REANA workspaces or their local copies.

From the repository root with Python, NumPy, SciPy and h5py, set
SNAPSHOT to the matched third-epoch `rust512-half.gz`. The [portable
bundle](../../../docs/C1_PERIODIC_DARK_MATTER.md#replay-the-matched-gadget-4-verdicts)
provides the original clustering protocol when the Git archive is absent.
The native snapshot and endpoint packets are still required.
Use a new directory for the extraction. The first
command below verifies all 16 receipts and lists the workflow names.
Skip the download loop if each packet is already under its case name.
The unpacker verifies each compressed packet and its individual files
before installing the archived case receipt as `receipt.json`.

```sh
set -e
base=benchmarks/cosmology/nonlinear-clock
python3 -B "$base/late_packets.py" > runs.txt
while read -r key run; do
    mkdir -p "packets/$key"
    reana-client download -w "$run" -o "packets/$key" endpoint.tar.gz
done < runs.txt
gzip -dc "$SNAPSHOT" > initial.csv
python3 -B "$base/late_packets.py" --unpack packets native
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
while read -r key run; do
    python3 -B "$base/late_review.py" initial.csv native --extract "$key"
done < runs.txt
python3 -B "$base/late_review.py" initial.csv native > measured.json
```

Compare against the retained measurements allowing for floating-point
roundoff across platforms. Each extraction recomputes the direct modes
and periodic groups from the verified endpoint. Recreate these caches
when checking the reduction independently.
