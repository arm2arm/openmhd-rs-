# One-free-fall-time HLLD cloud extension

The [extension registration](one-tff-registration.json) was frozen in
`7af9790b`. It inherits the original 100-cell molecular cloud and all
32 paired gates, including the +0.5% density floor. The original
[pressure-blend result](README.md) and [HLLD result](HLLD.md) retain
their separate half-time verdicts.

The only integration choice is to run the existing unmagnetized HLLD
case to one initial mean-density free-fall time, approximately 16.56 kyr.
The first 13 outputs retain the original times. The next 12 outputs
continue at the same cadence. The adaptive clock, maximum accepted
step count, mesh motion rule, and bounds on every step are inherited.

The extension emits the accumulated budgets and HLLD face counts at
half a free-fall time. With the original metric labels restored, the
reducer checks the entire first-half streams against the archived HLLD
pair, including all steps, cell values and budgets. It then regenerates
the archived half-time verdict and verifies the bytes. Four independent
half-time replay jobs check the original default horizon for both
flux methods on the same rebuilt executable.

At the one-free-fall-time endpoint, the reducer applies the original
32 gates. It also tracks the 10-owner core cohort at each output,
reports the first sampled density above the initial value and the first
sample meeting the 0.5% floor, and computes exact rectangular cell
overlaps with the four fixed centered cubes. The crossings are reported
at sampled times.

## REANA result on 2026-12-11

**The one-free-fall-time HLLD pair passed all 32 frozen gates.** Both
cases arrived at exactly one initial free-fall time in code units
(16.560 kyr). The gravity case took 80 accepted steps and the control
took 63. First-half streams, including all 13 snapshots, timestep
records, budgets, and face-method counts, matched their HLLD archives
byte-for-byte. The archived half-time 31/32 verdict reproduced exactly.
All four default-horizon replay streams also matched their original
pressure-blend or HLLD streams byte-for-byte.
[One-tff verdict and snapshot diagnostics](evidence/20261211-one-tff/verdict.json)

| Measurement | Initial | HLLD gravity at 1 t_ff | HLLD gravity off at 1 t_ff |
| --- | ---: | ---: | ---: |
| Mass-weighted core density (code units) | 0.532999 | 0.663893 | 0.177264 |
| Mean core cell volume (10⁻⁴ pc³) | 1.44580 | 0.92013 | 2.68476 |
| Gas mass in core cohort (solar masses) | 683.39 | 456.11 | 445.84 |
| Core inward speed (km/s) | 0 | 2.026 | −0.970 |
| Core x and y widths (pc) | 0.03750–0.05625 | 0.02365–0.06054 | 0.04762–0.06830 |
| Core z width (pc) | 0.07344 | 0.07317 | 0.08787 |
| Core temperature range (K) | 1000 | 1548–1582 | 737–803 |

The first sampled crossing of the initial core density was at frame 17
(0.7083 t_ff, 11.730 kyr, accepted gravity step 52). Its density was
already 2.40% above the initial value at that sample. At the endpoint
the moving core was 24.56% denser than initially, and its mean cell
volume was 36.36% smaller. The mass in those same 10 cell IDs fell
33.26%. Both evolutions kept exactly 100 persistent cells, positive
gas, zero magnetic field, and relative mass, work-corrected energy, and
GCL residuals of at most 2.18 × 10⁻¹⁵, 6.61 × 10⁻¹⁵, and
8.03 × 10⁻¹⁵, respectively. All 48,000 gravity and 37,800 control
face solves counted in their advancing stages used HLLD, with zero
HLL fallbacks and zero upwind solves.

![Core density, volume and mass through one initial free-fall time](evidence/20261211-one-tff/trajectory.png)

| Fixed cube half-width (cloud radii) | Gravity density change | Gravity-off density change |
| ---: | ---: | ---: |
| 0.25 | −15.19% | −60.92% |
| 0.50 | −17.85% | −58.34% |
| 0.75 | −22.08% | −55.78% |
| 1.00 | −20.00% | −26.72% |

Density in every fixed cube stayed below its initial value at every
post-initial sample. The registered result is compression in the moving
core cohort with a smaller mean cell volume and inward gas flow. Its
density increase coexists with loss of core cohort mass and lower mean
density over each fixed cube. These measurements delimit the result
to this coarse, periodic, pre-stellar experiment.

| Workflow | REANA name | REANA UUID |
| --- | --- | --- |
| Build and preflight | `gas-blob-moving100-one-tff-20261211-build.1` | `5cc7b79f-44e5-4441-a748-a3c01adfbc93` |
| Gravity | `gas-blob-moving100-one-tff-20261211-gravity.1` | `17b809e7-18c1-484d-b42f-d19396256cfe` |
| Gravity off | `gas-blob-moving100-one-tff-20261211-control.1` | `8ecafea5-cd87-47a1-8bd7-7e7e8c99efab` |

The one-time opt-in horizon switch required a new executable. The
build pinned Linux x86-64 and Rust 1.85.1 on source
`50533b35`. The two extensions and four replays reused the same
verified executable and ran as independent leaves. The archive
contains their workflow specifications, statuses, logs and raw
streams. The MP4 uses only the 25 snapshots from each validated
extension. It shows a z = +0.025 pc slice through the recorded cells.
[Build receipt](evidence/20261211-one-tff/build/build.json) ·
[Source manifest](evidence/20261211-one-tff/build/snapshot.json) ·
[Movie metadata and source digests](evidence/20261211-one-tff/movie.json)

## Reproduce

Submit from a clean checkout with REANA client credentials configured.
The build and preflight gate two independent one-tff evolutions and
four default-horizon replay jobs, each declared as one CPU and 2 GiB.

```sh
packet=benchmarks/gravity/gas-blob-moving-100
output=results/moving-cloud/replay-one-tff
python3 "$packet/reana.py" "$output" "gas-blob-moving100-one-tff-$(date -u +%Y%m%d%H%M%S)" \
  --unmagnetized-hlld --one-free-fall-time
python3 "$packet/check_one_tff.py" --preflight "$output/build/outputs/preflight.txt" \
  --replay-dir "$output" --plot "$output/trajectory.png" \
  "$output/gravity/outputs/stdout.txt" "$output/control/outputs/stdout.txt" > "$output/verdict.json"
```

Omit the optional `--plot` to reduce the snapshots without Matplotlib.
After a passing reduction, render the comparison using the stored states.

```sh
python3 "$packet/render_movie.py" --one-free-fall-time \
  --preflight "$output/build/outputs/preflight.txt" --verdict "$output/verdict.json" \
  "$output/gravity/outputs/stdout.txt" "$output/control/outputs/stdout.txt" "$output/comparison.mp4"
```

Verify and re-reduce the archived streams from the repository root.

```sh
packet=benchmarks/gravity/gas-blob-moving-100
evidence="$packet/evidence/20261211-one-tff"
(cd "$evidence" && shasum -a 256 -c sha256.txt)
replay=$(mktemp -d)
gzip -dc "$evidence/build/preflight.txt.gz" > "$replay/preflight.txt"
gzip -dc "$evidence/gravity/stdout.txt.gz" > "$replay/gravity.txt"
gzip -dc "$evidence/control/stdout.txt.gz" > "$replay/control.txt"
python3 "$packet/check_one_tff.py" --preflight "$replay/preflight.txt" \
  --replay-dir "$evidence" "$replay/gravity.txt" "$replay/control.txt" > "$replay/verdict.json"
cmp "$evidence/verdict.json" "$replay/verdict.json"
```
