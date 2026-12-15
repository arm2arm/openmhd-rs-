# Periodic endpoint search on a moving mesh

Solver `029c57b509528f170fb57f14a3e26159291ef0be` uses the existing periodic 2R
site directory during the accepted irregular drift. The previous
solver was `5f8ad5b501ce1b63b8a348946d4e0d175ff5e0a4`. See the [method, results and limits](../../../../benchmarks/m4/moving-bins/owners/scaling/compact/DRIFT_SITES.md).

## Coupled runs

REANA verified formatting and strict Clippy for the workspace and
MPICH driver. The workspace passed 1,017 tests with ten ignored
release cases. The MPI library passed three tests. Slurm job 5116
compiled the release driver and passed 216 vector-potential and 156
moving-mesh tests. The standalone driver added below was built and
linted separately.

The 17 cases follow the [synchronized polygon campaign](../../m3_synchronized_polygons/5f8ad5b501/README.md).
The 4³ tests use a deforming periodic gas mesh under the Lloyd
motion policy. The 8³ and 16³ tests use the periodic switching-wave
fixture. The solver uses binary64 arithmetic and a dimensionless ideal
gas with γ = 5/3. The switching wave records the trace of the cell
least-squares fit to the magnetic field and two oriented face flux
sums divided by cell volume. One uses arithmetic face means and the
other uses limited linear reconstruction. Each operator has its own
maximum, RMS, signed integral and contribution to the ordered digest.
The 4³ gas fixture has no wave divergence report.

The runner is `drift_case.py.txt`. The 17 receipt summaries
in `reana.json.gz` include hashes of the service identifiers.
Four distinct native images are stored once each under their SHA-256
names. Each build reproduces its own reference. The joint audit
checks both seals and compares the build-independent payload bytes.
This includes the pending cell registers of a two-rank prefix and a
four-rank continuation. The audit checks the new traffic against
the owner directory and tests that unexplained work is rejected.

## Two-node geometry

Revision `2b32a1c063f34a1d452fa49524f7e4960ee7304f` adds only the
[geometry comparison](../../../../apps/openmhd-mpi/examples/drift-sites.rs)
to the tested sources. Job 5117 built it with the large geometry
budget feature. The [Slurm runner](../../../../benchmarks/m4/moving-bins/owners/scaling/compact/drift_sites.sh)
and [collector](../../../../benchmarks/m4/moving-bins/owners/scaling/compact/drift_sites.py)
preserve relative CPU placements, per-rank work and the original
clock readings in the three `slurm-*.json` files.

| Job | Mode | Cells | MPI × workers | Result |
|---|---|---:|---|---|
| 5119 | Incident, one idle rank | 64 | 4 × 2 | All 510 faces matched |
| 5120 | Full supports | 4,096 | 8 × 1 | All 32,746 faces matched |
| 5121 | Incident supports | 4,096 | 8 × 1 | All 32,746 faces matched |

Replay the archive from the repository root with Python 3.12.

```bash
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_drift_sites.py -v
```
