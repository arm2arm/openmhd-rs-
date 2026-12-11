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
