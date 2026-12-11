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
