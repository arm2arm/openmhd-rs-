# Unmagnetized HLLD cloud comparator

The [method-only registration](hlld-registration.json) was frozen in `5c0891ed`.
It inherits the [pressure-blend baseline registration](registration.json),
including the absolute core-density increase floor of 0.5%. The same 100
initial cells, 1000 K gas, periodic PM gravity, slab velocity rule, adaptive
clock and endpoint are used in each pair.

The `--unmagnetized-hlld` selector retains the limited-linear face traces,
moving face frame, signal-weighted A-face completion and conservative
Heun/ALE exchange. It uses the library's existing unblended HLLD solver
with admissibility-checked HLL fallback. At zero normal field, the HLLD
rotational waves collapse to the contact. Preflight exercises an analytic
equal-pressure material contact translating with its face, requiring zero
mass flux and a recorded HLLD solve. The evolution counts HLLD, HLL
fallback and upwind methods only on the two flux stages of accepted
steps. The selector checks product geometry and zero field with the
total-energy closure. Its domain is the diagnostic Cartesian-product
cloud and its matched gravity-off control.

The cohort metrics follow the 10 owners whose initial centroids lie
inside the registered core. For a fixed spatial measurement, integrate
cell-average density with the exact overlap volumes of the rectangular
Voronoi cells and each centered cube. Half-widths are 0.25, 0.5, 0.75
and 1.0 cloud radii. Cube overlap coverage is checked against the exact
cube volume at every snapshot. These are comparison diagnostics. The
paired gate calculations use the original reducer and limits.

## REANA result on 2026-12-11

**The comparator passed 31 of 32 gates.** Both HLLD cases reached
8.280 kyr in 36 accepted steps. Initial snapshots matched the baseline
and all accepted and predictor states retained positive gas and zero
magnetic field. All 21,600 counted face solves in each case used HLLD.
The HLL fallback and upwind counts were both zero in both cases.
[Comparator verdict](evidence/20261211-hlld/verdict.json) ·
[Pressure-blend verdict](evidence/20261211/verdict.json)

<!-- replay: python3 hlld_tables.py core -->

| Endpoint measurement | Initial | Pressure blend, gravity | Pressure blend, gravity off | HLLD, gravity | HLLD, gravity off |
| --- | ---: | ---: | ---: | ---: | ---: |
| Mass-weighted core density (code units) | 0.532999 | 0.392929 | 0.285780 | 0.494137 | 0.324706 |
| Mean core cell volume (10⁻⁴ pc³) | 1.44580 | 1.34516 | 1.79561 | 1.31774 | 1.78946 |
| Mass in core cohort (solar masses) | 683.39 | 475.64 | 477.78 | 559.38 | 533.70 |

The method change reduced the gravity run's endpoint density loss
from 26.28% to 7.29%, a recovery of 18.99 percentage points. The HLLD
gravity run reached its lowest sampled core density at 0.292 initial
free-fall times, then recovered through the last snapshot. It still fell
short of the frozen 0.5% increase from the initial state. Its mean
core cell volume shrank 8.86% and its core density ended 52.18% above
the matched control. Core cohort mass fell at every sample in both
HLLD cases. Under gravity, unblended HLLD reduced the loss from
30.40% to 18.15%. Box mass stayed conserved within 2.18 × 10⁻¹⁵.

![Core density, volume and mass trajectories for both flux methods](evidence/20261211-hlld/trajectory.png)

<!-- replay: python3 hlld_tables.py cubes -->

| Fixed cube half-width (cloud radii) | Pressure blend, gravity | Pressure blend, gravity off | HLLD, gravity | HLLD, gravity off |
| ---: | ---: | ---: | ---: | ---: |
| 0.25 | −31.65% | −44.55% | −14.19% | −36.04% |
| 0.50 | −27.29% | −39.47% | −14.63% | −32.41% |
| 0.75 | −23.36% | −35.24% | −13.32% | −28.80% |
| 1.00 | −20.18% | −21.09% | −11.92% | −14.97% |

The pressure blend accounts for a substantial part of the density loss
in this comparison. With unblended HLLD and no fallback, density still
fell in every fixed cube and net ALE mass transport out of the core
cohort persisted. The two methods distinguish flux sensitivity at this
resolution. They leave the physical and numerical contributions to
the residual transport unresolved.
[Exact overlap comparison and all 13 times](evidence/20261211-hlld/comparison.json)

The HLLD gravity core ended at 1090–1115 K, with x and y widths of
0.03330–0.05836 pc and z width of 0.07418 pc. The HLLD control core
ended at 877–926 K. The peak work-corrected gas energy and GCL residuals
over both cases were 2.37 × 10⁻¹⁵ and 6.35 × 10⁻¹⁵. Both case
archives retain all 13 snapshots. The MP4 was conditional on all gates passing.

| Workflow | REANA name | REANA UUID |
| --- | --- | --- |
| Build and preflight | `gas-blob-moving100-hlld-20261211-build.1` | `run-ref-013` |
| Gravity | `gas-blob-moving100-hlld-20261211-gravity.1` | `run-ref-014` |
| Gravity off | `gas-blob-moving100-hlld-20261211-control.1` | `run-ref-015` |

The common Linux release executable was built with Rust 1.85.1 from
`5218506bb4f0ded2b7b4a64d77796869d56197cc`. Preflight passed
the zero-field moving contact and original initial-state checks.
The two independent leaves declared one CPU and 2 GiB each.
[Build receipt](evidence/20261211-hlld/build/build.json) (redacted copy) ·
[Source manifest](evidence/20261211-hlld/build/snapshot.json)

## Reproduce

Submit from a clean checkout with REANA client credentials configured.
The build and preflight gate the two concurrent 1-CPU, 2 GiB leaves.

```sh
packet=benchmarks/gravity/gas-blob-moving-100
baseline="$packet/evidence/20261211"
output=results/moving-cloud/replay-hlld
python3 "$packet/reana.py" "$output" "gas-blob-moving100-hlld-$(date -u +%Y%m%d%H%M%S)" \
  --unmagnetized-hlld
gzip -dc "$baseline/gravity/stdout.txt.gz" > "$output/baseline-gravity.txt"
gzip -dc "$baseline/control/stdout.txt.gz" > "$output/baseline-control.txt"
python3 "$packet/check.py" --preflight "$output/build/outputs/preflight.txt" \
  "$output/gravity/outputs/stdout.txt" "$output/control/outputs/stdout.txt" > "$output/verdict.json"
python3 "$packet/compare_hlld.py" --plot "$output/trajectory.png" \
  "$output/baseline-gravity.txt" "$output/baseline-control.txt" \
  "$output/gravity/outputs/stdout.txt" "$output/control/outputs/stdout.txt" > "$output/comparison.json"
```

Omit the optional `--plot` to reduce snapshots without Matplotlib.

Verify and re-reduce both archived comparator streams from the repository root.
The paired reducer returns 1 for the recorded failed gate.

```sh
packet=benchmarks/gravity/gas-blob-moving-100
baseline="$packet/evidence/20261211"
evidence="$packet/evidence/20261211-hlld"
(cd "$evidence" && shasum -a 256 -c sha256.txt)
replay=$(mktemp -d)
gzip -dc "$baseline/gravity/stdout.txt.gz" > "$replay/baseline-gravity.txt"
gzip -dc "$baseline/control/stdout.txt.gz" > "$replay/baseline-control.txt"
gzip -dc "$evidence/build/preflight.txt.gz" > "$replay/preflight.txt"
gzip -dc "$evidence/gravity/stdout.txt.gz" > "$replay/gravity.txt"
gzip -dc "$evidence/control/stdout.txt.gz" > "$replay/control.txt"
rc=0
python3 "$packet/check.py" --preflight "$replay/preflight.txt" \
  "$replay/gravity.txt" "$replay/control.txt" > "$replay/verdict.json" || rc=$?
test "$rc" -eq 1
cmp "$evidence/verdict.json" "$replay/verdict.json"
python3 "$packet/compare_hlld.py" "$replay/baseline-gravity.txt" "$replay/baseline-control.txt" \
  "$replay/gravity.txt" "$replay/control.txt" | cmp "$evidence/comparison.json" -
```
