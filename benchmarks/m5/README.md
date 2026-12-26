# OpenMHD-RS scientific validation and architecture report

26 December 2026 · M0–M5 · [Release criteria](../../docs/VALIDATION.md#physics-benchmark-matrix) · [Methods and limitations](../../docs/CORE_SOLVER_LIMITS.md)

The release **m5-science-v1** collects the evidence for the registered core
methods. A result belongs to the revision, flux profile, geometry and time
integrator in its record. Replaying a reduction checks that record. It does
not rerun a simulation with the latest executable or extend a qualification
to other geometries. No production binary, runtime or dependency source tree
is distributed.

## Reproduce the report

Use the tag for the release or the candidate commit during review. From a
Git checkout with that revision, use Python 3.12 and NumPy 2.5.5 with SciPy
1.18.1, as in [CI](../../.github/workflows/ci.yml). The archive needs about
5 GB unpacked. The commands below use a fresh destination outside the checkout.

```sh
set -eu
rev=m5-science-v1
work=$(mktemp -d)
git archive --format=tar "$rev" > "$work/source.tar"
python3 -B benchmarks/m5/verify_export.py "$rev" < "$work/source.tar"
mkdir "$work/source"
tar -xf "$work/source.tar" -C "$work/source"
python3 -B benchmarks/m5/audit_payloads.py "$work/source"
cd "$work/source"
python3 -B benchmarks/m5/reproduce.py
```

[Export verification](verify_export.py) compares every member's path, execution
permission and content with its Git blob, independently checks [104 pinned
files](notices.sha256) and prints a SHA-256 digest of the ordered file manifest.
Each manifest line is the executable bit, one space, the hexadecimal SHA-256,
two spaces, the path and LF. Compare with the annotated tag. The manifest
does not depend on compression or tar timestamps. The [44 exclusions](../../.gitattributes)
are historical receipts containing Linux executables, including compressed
programs inside other archives. The [payload audit](audit_payloads.py) inspects
the nested gzip, XZ, tar, ZIP and split archives of this trusted distribution
for native file signatures and package names. The complete originals
remain accessible in Git. These exclusions leave every input to the report
available. The broader development checks, including old-source and machine-specific
replays, use a full checkout and the two environments in CI.

The [offline driver](reproduce.py) fails on a missing or changed table, a changed
release decision or a broken input check. It uses no network, Git history, MPI
installation or simulator. The original jobs used Rust, binary64 and code
units. The linked plans specify the physical scales, domain, equation of state,
seeds, step controls and deployment for each comparison. Large raw duplicates
can be external. For example, the [M1 archive](../../tests/reference/m1_final_acceptance/README.md)
keeps the independent reductions, projected bins, input hashes and receipts.
It cannot regenerate every snapshot. Its outer verifier checks integrity and
leaves acceptance to the [recorded decision](../../tests/reference/m1_final_acceptance/acceptance.json).

## Evidence for the eleven benchmark families

| Family | Configuration and reference | Archived measurements and limits |
| --- | --- | --- |
| Gas dynamics | [Planar sound wave and reflected Sod fans](../m2/planar-motion/README.md), [characteristics and Rankine–Hugoniot jump](../m2/planar-motion/compare.py) | [12 completed traces](../../tests/reference/m2_planar_motion/d81879a434/) and [four earlier stops](../../tests/reference/m2_planar_motion/184ffe86d0/). The uniform longitudinal field exerts no force. |
| Alfvén wave | [2.5D plan](../../docs/M1_FULL_VALIDATION_PLAN.md), [3D wave families](../m2/deforming-ladder/PROTOCOL.md) | [Eight 2.5D ladders](../../tests/reference/m1_final_acceptance/evidence/fresh/waves_independent.json.gz) and [48 full 3D periods](../m2/deforming-ladder/c4/README.md). The 64³ field errors span 0.170–1.958%. |
| Brio–Wu | [Input](../m0/athinput.brio) and [Athena++ profiles](../../tests/reference/external_mhd/) | [Independent reductions](../../tests/reference/m1_final_acceptance/evidence/fresh/shock/), [scope of the Bx limit](../m1/shock-bx-amendment.json). |
| Field loop | [M1 cases](../m1/packet-v2.json), periodic prescribed transport | [Medium boost pairs](../../tests/reference/m1_final_acceptance/evidence/fresh/medium_independent.json.gz) and [F01/F02 replays](../m2/advection/ARCHIVE_REPLAY.md). The original strict F01 misses stand. |
| 2D Orszag–Tang | [Input](../m0/athinput.vortex), [Athena++ curves](../../tests/reference/external_mhd/) | [Independent bins and errors](../../tests/reference/m1_final_acceptance/evidence/fresh/vortex/), N = 64, 128 and 256. |
| 3D advection and vortex | [Frozen C03 matrix](../m2/c03/freeze_v1.json), [reference and spectral rules](../m2/c03/reference_accuracy_v1.json) | [Drift staging and endpoints](../../tests/reference/m2_c03_recovery/bdeda42e1f/), [earlier failed matrix](../m2/c03/RESULTS.md). Regular fixed and rigid-rest only. |
| Magnetic blast | [CT controls](../m2/c03/athena/) and [selection before recovery](../m2/c03/recovery/selection-drift.json) | [Stage minima, inversion, spectrum and field checks](../m2/c03/RECOVERY.md#drift-28-case-review). |
| Magnetorotational instability | [Axisymmetric linear waves](../m4/orbital-wave/PROTOCOL.md) | [Growth 0.7494 against 0.7500](../m4/orbital-wave/README.md) at 32³. No azimuthal variation or saturation. |
| Magnetized collapse | [Self-gravitating slab](../m4/magnetic-collapse/PROTOCOL.md) | [Adaptive 32³ results](../m4/magnetic-collapse/README.md) through 3.3 times the mean density. Higher contrasts lost positivity. No rotating core or outflow test. |
| Clocks and refinement | [Moving intervals](../m4/moving-bins/RESULTS.md), [adaptive waves](../m4/jeans-refinement/PROTOCOL.md), [clock plan](../m4/wave-clocks/PROTOCOL.md) | [Splits and merges](../m4/jeans-refinement/README.md), [owner changes with pending flux](../m4/wave-clocks/README.md) and [synchronized control](../m4/jeans-wave/README.md). |
| MPI and Rayon | [Cross-layout restart plan](../m3/restart/PLAN.md), [two-node scaling plan](../m4/moving-bins/owners/scaling/PLAN.md) | [Open MPI and MPICH receipts](../../tests/reference/m3_collective_restart/2244a9b5d9/), [rank, thread, traffic and memory records](../../tests/reference/m3_moving_owners/92d54e5f1a/). |

## Physical measurements

The [table generator](report.py) reads independent M1 measurements and runs
the original Drift reviewer on the 24 staging rows and four endpoints. The
first table gives the regular unboosted reference errors and the worst loop
difference among eight boost pairs. The second reports the [mean absolute
density difference on the common 16³ grid](../m2/c03/review_c03_fields.py),
maximum normalized stage budget error and three dimensionless
endpoint RMS divergences. The cell estimator fits a least-squares gradient.
The other two sum normal fluxes over faces using arithmetic and limited
reconstructed fields. The [C03 definition](../../docs/CORE_SOLVER_LIMITS.md#magnetic-variables-interpolation-and-rates)
uses the volume RMS of `r div(B) / (|B| + 1e-12 B_scale)` with equal-volume
sphere radius r. The [paired wave diagnostic](../m2/paired-divergence/PROTOCOL.md)
below has a different normalization.

<!-- replay: python3 report.py -->

| 2.5D reference | Measurement |
| --- | ---: |
| Cases / checks / boost pairs | 214 / 58 / 99 |
| Alfvén, lowest fitted order of B | 1.8834 |
| Field loop, largest boost difference in B / amplitude | 4.413e-14 |
| Brio–Wu, N = 1024, density L1 / L2 | 0.0022089 / 0.010491 |
| Orszag–Tang, N = 256, density L1 / L2 | 0.0073882 / 0.011821 |

| Drift, 64³ | Density error | Max budget | Cell LS | Face mean | Limited face |
| --- | ---: | ---: | ---: | ---: | ---: |
| blast-n64-fixed | 0.001346 | 1.101e-13 | 3.708e-05 | 3.708e-05 | 3.903e-05 |
| blast-n64-rigid | 0.00119 | 5.262e-14 | 3.718e-05 | 3.718e-05 | 3.848e-05 |
| vortex-n64-fixed | 0.007568 | 8.195e-14 | 2.192e-02 | 2.192e-02 | 2.568e-02 |
| vortex-n64-rigid | 0.009517 | 6.080e-14 | 2.580e-02 | 2.580e-02 | 2.704e-02 |

Drift passed 6/6 deciding checks over 28 cases, including 8 boost comparisons.

### Gas budgets and convergence

For each centroid-regularized trace the driver integrates the analytic
density over the final Voronoi intervals. L1 is the width-weighted absolute
error and L2 is the square root of the width-weighted squared error.
Mass and energy drifts are relative to their initial totals. The largest
absolute momentum drift is divided by the initial mass. L2 is an
additional diagnostic with no new pass threshold.

| Flow | N | Density L1 | Density L2 | Mass drift | Momentum drift | Energy drift |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| wave | 16 | 0.001496 | 0.001778 | 4.654e-15 | 1.818e-17 | 2.955e-15 |
| wave | 32 | 0.0004165 | 0.0005609 | 3.989e-15 | 3.030e-17 | 4.309e-15 |
| wave | 64 | 0.0001005 | 0.0001575 | 1.064e-14 | 3.982e-17 | 7.510e-15 |
| sod | 16 | 0.02489 | 0.03902 | 2.763e-15 | 2.490e-17 | 2.409e-15 |
| sod | 32 | 0.01431 | 0.02434 | 3.158e-15 | 2.890e-17 | 3.533e-15 |
| sod | 64 | 0.01192 | 0.0211 | 3.947e-15 | 6.770e-17 | 5.299e-15 |

### Limits on a magnetic interpretation

The tests do not supply every [diagnostic](../../docs/VALIDATION.md#diagnostics-required-in-every-physics-case)
for every problem. For both the [orbital wave](../m4/orbital-wave/PROTOCOL.md)
and [slab](../m4/magnetic-collapse/PROTOCOL.md), the 8³ and 16³ pilot results
were known when the limits were set. Only 32³ was unseen. The orbital wave
checks mass, vertical momentum, pressure and residuals. It lacks a complete
energy ledger for the orbital sources, paired divergence, a gauge comparison
and a transformed boost comparison. Its linear growth result cannot supply
those checks.

[Paired divergence](../m2/deforming-ladder/c4/DIVERGENCE.md) compares each
operator with itself on the exact field. The older raw trend fails in
eight of twelve families. The [strong wave](../m2/flow-mesh/README.md)
reaches 0.0161 locally against 0.01 and the [equal-field gauge test](../m2/gauge-moving/README.md)
misses its order bound. The [implementation register](../../docs/CORE_SOLVER_LIMITS.md)
maps the paper equations, engineering choices, changes and missing physics.
The periodic MHD results do not qualify magnetized galaxies or discs.

## Architecture and cost

The [moving solver](../../crates/mhd-vector-pot/src/moving3.rs) updates gas
integrals on shared faces and reconstructs B from a potential and a separate
mean field. Rank-local work includes faces and reconstruction. The global
induction solve and replicated state limit scaling. [Resuming on 96 ranks](../m3/restart/README.md)
took 26.09 s in the median, including the remaining evolution, against
125.46 s for the earlier reader. The [two-node study](../m4/moving-bins/owners/scaling/README.md)
matched serial on every one of 36 MPI trials. The 16³ advance took 50.51 s
in serial and 12.36 s with four ranks and eight workers each. Weak efficiency
was 14.5–36.2%. See the [plotting script](../m4/moving-bins/owners/scaling/plot_scaling.py),
[one-to-eight-node comparisons](../m3/node-scaling/README.md), [newer solver timings](../m2/shared-solve/README.md)
and [two scheduled ten-case arrays](../../docs/M5_GEOMETRY_RELEASE.md).
The full-period wave and the scaling experiments used separate revisions.

## Distribution

Cite [OpenMHD-RS](../../CITATION.cff) with the tag and the revision of the
experiment used. Original source is [MIT](../../LICENSE). [Third-party notices](../../THIRD_PARTY.md)
include the [Athena++ grant](../../tests/reference/external_mhd/ATHENA_LICENSE.txt),
[backend notices](../../docs/galaxy/dependency_audit/release_notice_candidate/THIRD_PARTY.md)
and [package review](../../docs/DEPENDENCIES.md) for all four active lockfiles.
No redistribution of operator-supplied cooling data is part of this release.
A binary or container would need a separate review of its actual features,
components, source obligations and native libraries.
